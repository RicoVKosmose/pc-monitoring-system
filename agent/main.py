import signal
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from collector import TelemetryCollector
from config import load_config
from overlay import HudOverlay
from sender import TelemetrySender
from tray import SystemTrayManager


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    config = load_config()
    collector = TelemetryCollector()

    # Запускаем фоновую отправку в RabbitMQ
    sender = TelemetrySender(collector, config)
    sender.start()

    overlay = HudOverlay(collector)
    tray_manager = SystemTrayManager(overlay)

    def shutdown():
        sender.stop()
        tray_manager.quit_app()

    signal.signal(signal.SIGINT, lambda *_: shutdown())
    sigint_timer = QTimer()
    sigint_timer.start(500)
    sigint_timer.timeout.connect(lambda: None)

    overlay.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

    # .venv\Scripts\activate