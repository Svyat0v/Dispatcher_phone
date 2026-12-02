import logging

logger = logging.getLogger(__name__)

from pathlib import Path

import paramiko

from app.database.connection import BASE_DIR


RECORDINGS_DIR = BASE_DIR / "recordings"

REMOTE_DIR = "/var/spool/asterisk/monitor"


class RecordingService:

    def __init__(self, host, username, password, port=22):

        self.port = port
        self.host = host
        self.username = username
        self.password = password

        RECORDINGS_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

    def download_recording(self, filename):

        if (
            not filename.endswith(".wav")
            or "/" in filename
            or "\\" in filename
        ):
            raise ValueError("Недопустимое имя файла")

        remote_path = f"{REMOTE_DIR}/{filename}"

        local_path = RECORDINGS_DIR / filename

        temp_path = RECORDINGS_DIR / f"{filename}.part"

        try:

            with paramiko.SSHClient() as ssh:

                ssh.load_system_host_keys(
                    str(Path.home() / ".ssh" / "known_hosts")
                )

                ssh.connect(
                    hostname=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    timeout=10,
                    auth_timeout=10,
                    banner_timeout=10
                )

                with ssh.open_sftp() as sftp:

                    sftp.get_channel().settimeout(30)

                    sftp.get(
                        remote_path,
                        str(temp_path)
                    )

            temp_path.replace(local_path)

            return str(local_path)

        except Exception as error:

            temp_path.unlink(missing_ok=True)

            logger.error("Ошибка загрузки записи (%s)", type(error).__name__)

            return None
