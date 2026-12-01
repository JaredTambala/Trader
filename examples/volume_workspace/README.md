# Volume investigation

Open `volume.py` and `test_volume.py` in the Explorer. From **Terminal → New Terminal**, run:

```sh
python -m pytest -q test_volume.py::test_future_volume_cannot_change_tuesday
```

The two histories share Monday’s 100 shares and Tuesday’s 150 shares. Changing Wednesday’s observation must leave Tuesday’s 50% change intact. The calculation uses synthetic observations to exercise the shared workspace. The research definition and independent acceptance cases are decided separately.
