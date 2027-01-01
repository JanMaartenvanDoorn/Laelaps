# SPDX-FileCopyrightText: 2026 Jan Maarten van Doorn <laelaps@vandoorn.cloud>
#
# SPDX-License-Identifier: MPL-2.0
"""Defines the main loop."""

import asyncio
import re
import signal
from types import FrameType

import structlog
import toml
from email_validator import EmailNotValidError, caching_resolver, validate_email
from pydantic import SecretStr, ValidationError

from laelaps.alias_generation_and_verification import AliasInformationExtractor
from laelaps.config_model import ConfigModel
from laelaps.database_repository import DatabaseRepository
from laelaps.email_headers_models import EmailHeaders, Result
from laelaps.email_headers_parser import SERVER_SIDE_CHECKS, EmailHeadersParser
from laelaps.imap_repository import CONNECTION_ERRORS, IMAPRepository

INITIAL_RECONNECT_DELAY: int = 5  # Seconds to wait before the first reconnect
MAXIMUM_RECONNECT_DELAY: int = 300  # Upper limit of the wait, it doubles every time


class SignalHandler:
    """Simple class to handle termination signals."""

    _keep_monitoring: bool = True

    def __init__(self):
        """Initialize signal handler."""
        self.logger = structlog.getLogger(self.__class__.__name__)
        signal.signal(signal.SIGINT, self._exit_gracefully)
        signal.signal(signal.SIGTERM, self._exit_gracefully)

    def keep_monitoring(self) -> bool:
        """Tell if we need to keep monitoring."""
        return self._keep_monitoring

    def _exit_gracefully(self, signum: int, frame: FrameType) -> None:
        """Exit monitor gracefully."""
        self.logger.info(
            "Exiting gracefully, this may take a while.",
            signum=signum,
            frame_lineno=frame.f_lineno,
        )

        self._keep_monitoring = False


async def idle_loop(
    host: str, username: str, password: SecretStr, mailbox: str, config: dict
) -> None:
    """Monitor the mailbox and reconnect when the connection is lost.

    The wait before a reconnect doubles after each failure. It starts again at the initial value when a connection
    lasted longer than the maximum wait.

    :param username: Username to log in to the imap server
    :param password: Password to log in to the imap server
    :param mailbox: Folder that needs to be monitored
    :param host: Host of the imap server
    :param config: Dict that contains user config.

    """
    signal_handler = SignalHandler()
    logger = structlog.getLogger("Imap Monitor")
    loop = asyncio.get_running_loop()
    delay = INITIAL_RECONNECT_DELAY

    while True:
        started = loop.time()
        try:
            await monitor_mailbox(
                host, username, password, mailbox, config, signal_handler
            )
            return
        except CONNECTION_ERRORS as exception:
            if loop.time() - started > MAXIMUM_RECONNECT_DELAY:
                delay = INITIAL_RECONNECT_DELAY
            logger.warning(
                "Connection lost, reconnecting.",
                error=repr(exception),
                wait_seconds=delay,
            )

        # Sleep in short steps, so that a termination signal is handled quickly
        for _ in range(delay):
            if not signal_handler.keep_monitoring():
                return
            await asyncio.sleep(1)
        delay = min(delay * 2, MAXIMUM_RECONNECT_DELAY)


async def monitor_mailbox(
    host: str,
    username: str,
    password: SecretStr,
    mailbox: str,
    config: dict,
    signal_handler: SignalHandler,
) -> None:
    """Monitor the mailbox over a single connection.

    Handles the actual imap IDLE loop that monitors for new messages on the server.

    :param host: Host of the imap server
    :param username: Username to log in to the imap server
    :param password: Password to log in to the imap server
    :param mailbox: Folder that needs to be monitored
    :param config: Dict that contains user config.
    :param signal_handler: Tells when to stop monitoring.

    """
    # Start context manager
    async with IMAPRepository(
        host=host, username=username, password=password, mailbox=mailbox
    ) as imap_repository:
        logger = structlog.getLogger("Imap Monitor")
        logger.info("Monitoring folder.", folder=mailbox)

        # Start loop
        while signal_handler.keep_monitoring():
            # Wait until a new email message is received by the server.
            idle = await imap_repository.wait_for_new_email_message()

            # Get Uids of new messages
            email_uids = await imap_repository.get_uids_new_messages()

            # Handle the new emails, usually this is only one. However in the event that there are multiple new messages we process all of them.
            for uid in email_uids or []:
                # Get the new email message from the server.
                binary_email_headers = (
                    await imap_repository.get_raw_new_email_headers_from_server(uid)
                )

                # Parse email headers
                if binary_email_headers:
                    email_headers = EmailHeadersParser(
                        config["user"]["own_domains"]  # type: ignore
                    ).parse(binary_email_headers)

                    # Validate and decide target folder
                    target_folder = decide_target_folder(email_headers, config)

                    # Move email to target folder
                    await imap_repository.move_email_to_folder(uid, target_folder)

            # Wait for idle
            await asyncio.wait_for(idle, 1)


def decide_target_folder(email_headers: EmailHeaders, config: dict) -> str:
    """Validate email message and decide to which folder the message has to be moved.

    A message passes when all checks on the sender pass, and the alias has a valid signature or is registered for the
    domain of the sender.

    :param email_headers: Parsed email headers.
    :param config: Dict that contains user config.
    :return: Target folder on the imap folder.

    """
    logger = structlog.getLogger("Receive email listener")

    validations = {}

    # Validate alias itself
    alias_information_extractor = AliasInformationExtractor(
        config["encryption"]["key"], config["user"]["own_domains"][0]
    )

    alias_verification = alias_information_extractor.extract_and_validate_information(
        email_headers["to_address"][0]
    )
    validations["alias_verification"] = alias_verification[
        "passed_signature_verification"
    ]

    # Validate from address, including DNS MX verification
    try:
        from_address_validation = validate_email(
            email_headers.from_address, dns_resolver=caching_resolver(timeout=10)
        )
        validations["from_address_validation"] = bool(from_address_validation)
    except EmailNotValidError as exception:
        logger.error(
            "From address is not a valid email address.",
            alias=email_headers.from_address,
            exception=exception.__class__.__name__,
        )

        validations["from_address_validation"] = False

    # Check if server-side authentication(DKIM, SPF, DMARC) has passed
    validations.update(
        {
            attribute: email_headers.authentication_results[attribute] == Result.PASSED
            for attribute in SERVER_SIDE_CHECKS
        }
    )

    # Check if email was transferred using TLS
    # For now ok if any of the transactions used TLS
    # TODO make this more advanced such that TLS is required for all transactions outside own MTA's
    validations["tls"] = any(transfer.tls for transfer in email_headers.received)

    sender_is_trusted = all(
        passed for name, passed in validations.items() if name != "alias_verification"
    )

    # Validate if alias was registered for sending domain
    # Get relations for this alias (to_address)
    database_repository = DatabaseRepository()
    allowed_domains = database_repository.get_allowed_domains(
        email_headers.to_address[0]
    )

    # Check if domain matches any of the allowed options
    from_domain = email_headers.from_address.split("@")[1]

    allowed_domain_pattern = re.compile(
        r"([a-z0-9]*?\.){0,3}?" + from_domain.replace(".", r"\.")
    )
    # Match the full domain, otherwise "from.co" is accepted when "from.com" is registered
    validations["send_from_allowed_domain"] = any(
        allowed_domain_pattern.fullmatch(domain) for domain in allowed_domains
    )

    if sender_is_trusted and (
        validations["alias_verification"] or validations["send_from_allowed_domain"]
    ):
        logger.info(
            "Validation passed.", **validations, alias=email_headers.to_address[0]
        )
        return config["user"]["target_folder_verified"]

    logger.info("Validation failed.", **validations, alias=email_headers.to_address[0])

    return config["user"]["target_folder_failed_validation"]


def main() -> None:
    """Run the main loop."""
    logger = structlog.getLogger("Main")
    # Try to get config from file
    config = None
    try:
        # Build config from file
        config_from_file = toml.load("./config.toml")
        config = ConfigModel.model_validate(config_from_file)
    except FileNotFoundError:
        logger.warning("Config file not found.")

    # Try to get config from environment variables if file is not found
    if config is None:
        try:
            config = ConfigModel()  # type: ignore
        except ValidationError:
            logger.warning("Environment variable not found.")

    if config is None:
        logger.error("No config found, exiting.")
        return

    config_dict = config.model_dump()

    logger.info("Starting monitor.")
    asyncio.run(idle_loop(**config_dict["imap"], config=config_dict))
