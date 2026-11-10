"""Patrón Singleton explícito (metaclase) para componentes con estado compartido."""
from threading import Lock
from typing import Any, ClassVar


class SingletonMeta(type):
    _instances: ClassVar[dict[type, Any]] = {}
    _lock: ClassVar[Lock] = Lock()

    def __call__(cls, *args, **kwargs):
        if cls not in SingletonMeta._instances:
            with SingletonMeta._lock:
                if cls not in SingletonMeta._instances:
                    SingletonMeta._instances[cls] = super().__call__(*args, **kwargs)
        return SingletonMeta._instances[cls]

    @classmethod
    def reset(mcs, target: type | None = None) -> None:
        """Solo para pruebas: descarta la instancia (o todas)."""
        with mcs._lock:
            if target is None:
                mcs._instances.clear()
            else:
                mcs._instances.pop(target, None)
