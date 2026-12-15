from app.integrations.max_bot.config import USER_DIR


def acquire_poll_lock(bot_id):
    from PySide6.QtCore import QLockFile
    if type(bot_id) is not int or not 0 < bot_id <= 2**63 - 1:
        raise ValueError('Некорректный ID бота')
    directory = USER_DIR / 'DispatcherPhone' / 'locks'
    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / f'max_{bot_id}.lock'))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None
