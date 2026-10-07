from jarvis.config import load_settings
from jarvis.core.logging import configure_logging
from jarvis.interfaces.http import serve


def main() -> None:
    settings = load_settings()
    configure_logging(settings.log_level)
    serve(settings)


if __name__ == "__main__":
    main()
