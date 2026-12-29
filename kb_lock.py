"""Process-local index synchronization; concurrent readers, exclusive writers."""
import threading
from contextlib import contextmanager
from functools import wraps

_condition = threading.Condition(threading.RLock())
_readers = 0
_reader_depth = {}
_writer = None
_depth = 0
_waiting_writers = 0

@contextmanager
def _access(write):
    global _readers, _writer, _depth, _waiting_writers
    owner = threading.get_ident()
    with _condition:
        if write:
            if _writer == owner:
                _depth += 1
            else:
                if _reader_depth.get(owner, 0):
                    raise RuntimeError("Index read locks cannot be upgraded to write locks")
                _waiting_writers += 1
                try:
                    _condition.wait_for(lambda: _writer is None and _readers == 0)
                    _writer, _depth = owner, 1
                finally:
                    _waiting_writers -= 1
        else:
            _condition.wait_for(lambda: _writer == owner or _reader_depth.get(owner, 0) or (_writer is None and not _waiting_writers))
            _readers += 1
            _reader_depth[owner] = _reader_depth.get(owner, 0) + 1
    try:
        yield
    finally:
        with _condition:
            if write:
                _depth -= 1
                if not _depth:
                    _writer = None
            else:
                _readers -= 1
                _reader_depth[owner] -= 1
                if not _reader_depth[owner]:
                    del _reader_depth[owner]
            _condition.notify_all()

def _decorate(function, write):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _access(write):
            return function(*args, **kwargs)
    return wrapped

def index_access(function):
    return _decorate(function, True)

def index_read(function):
    return _decorate(function, False)
