# Forward SPY observation

Run the following once per observation using the existing Midas Python environment. Use a private local state directory. The command polls the configured Cronkite feeds under their existing cooldown, reads SPY minute bars from Webull PaperTrade and records Carnac, Jones and Joe together.

```powershell
& C:\Dev\midas_touch\.venv\Scripts\python.exe -B -m midas_core.forward_observation --directory "$env:LOCALAPPDATA\Midas\ForwardObservation"
```

Joe records the reason for abstaining and links the prediction and available market evidence. An aligned direction is a hypothetical observation. There is no order intent, broker submission, fill, or performance result. Entry liquidity, the frozen entry schedule and actual paper execution are separate gates. A missing, late or incomplete current five-minute bar window leaves Jones unavailable. The records distinguish feed delay, original source clocks, read receipt time and local decision time.

The observation journal is `forward.sqlite3`. Each run prunes observations older than six calendar months. Existing raw archive and backup retention controls remain applicable. Keep private data out of Git and cloud-synchronized folders. Stop scheduled collection before moving its state.
