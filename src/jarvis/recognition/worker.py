"""Apply POSIX limits before exec: no grandchild survives a cancellation."""
import os
import sys
from jarvis.recognition.usage import CPU_SECONDS


def main():
    if os.name == 'posix':
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
        resource.setrlimit(resource.RLIMIT_AS, (2*1024**3, 2*1024**3))
        resource.setrlimit(resource.RLIMIT_FSIZE, (128*1024, 128*1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    os.execv(sys.argv[1], sys.argv[1:])


if __name__ == '__main__':
    main()
