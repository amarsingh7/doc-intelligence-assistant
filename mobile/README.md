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

Debug builds are slow on a phone: animations and scrolling stutter. To check smoothness or record a demo, use a release build:

```
flutter build apk --release --dart-define=API_URL=http://192.168.1.20:8000
flutter install --release                  # or: adb install build/app/outputs/flutter-apk/app-release.apk
```

## Look and feel

- **Theme:** [lib/theme.dart](lib/theme.dart) holds one indigo seed colour, light and dark themes that follow the phone's setting, flat rounded cards, and a pill-shaped input.
- **Documents screen:**
  - an app bar with the app's name that stays at the top and tints when the list scrolls under it;
  - a "Documents" heading with a count, then a card per PDF, with an upload card and progress bar while a file is indexed;
  - pull to refresh in every state, including after an error.
- **Bottom sheets** (document details, cited passage): the app draws behind the phone's navigation bar, so each sheet adds that bar's height below its content. Without it, the last row is hidden on phones with an opaque bar, such as MIUI.
- **Chat screen:**
  - question bubbles on the right and answers on the left;
  - `[1]` markers highlighted in the answer, a "Page 2" chip per source that opens the passage, and a copy button;
  - while the model answers, moving dots and a seconds counter.
- **Smoothness:**
  - lists build only the rows on screen;
  - the progress bar and the dots repaint on their own layer;
  - chat entries are keyed, so an answer replacing its "reading" bubble animates in place instead of rebuilding the list.

## Test

```
flutter analyze
flutter test                               # no backend needed
$env:LIVE_API_URL = "http://127.0.0.1:8000"; flutter test test/live_backend_test.dart   # against the real backend
```
