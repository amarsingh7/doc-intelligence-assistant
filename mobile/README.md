# Doc Assistant (Flutter app)

Upload PDFs, ask questions about one of them, and get answers with page citations.
The app talks to the FastAPI backend in [`../backend`](../backend); how it works is in
[docs/weeks/week-06-flutter-app.md](../docs/weeks/week-06-flutter-app.md).

## Run

Start the database, Ollama and the backend first (see the backend notes), then:

```
flutter pub get
flutter run -d chrome                      # web: backend at http://127.0.0.1:8000
flutter run -d emulator-5554               # Android emulator: backend at http://10.0.2.2:8000
flutter run --dart-define=API_URL=http://192.168.1.20:8000   # a phone on the same Wi-Fi
```

For a phone, use the laptop's Wi-Fi IP (`ipconfig`). The backend in Docker already accepts connections from the network; uvicorn needs `--host 0.0.0.0`. On a Xiaomi phone, turn on "Install via USB" in Developer options, or the install is refused.

## Test

```
flutter analyze
flutter test                               # no backend needed
$env:LIVE_API_URL = "http://127.0.0.1:8000"; flutter test test/live_backend_test.dart   # against the real backend
```
