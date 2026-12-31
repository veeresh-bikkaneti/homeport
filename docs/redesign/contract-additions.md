# Contract additions: fields the mockup stills need

Part of `contract.md`; read both.

All additive. The same reading rule applies; sentences come from Python.

| Field | Lane | Meaning |
|---|---|---|
| `screens.monitor.requests[].load` | A | seconds spent loading the model |
| `screens.monitor.requests[].speed_note`, `.context_note` | A | the sentence under Speed and under Context window |
| `live.fit_text` | A | the sentence under graphics memory |
| `live.keep` | A | true while the model is set to stay loaded |
| `live.note` | A | `{title, text}` advice card; both empty hides it |
| `screens.agents.passthrough` | A | pass-through port |
| `screens.agents.list[].connect_cmd` | A | command for "Show me how to connect", sent to `/api/run` |
| `screens.models.list[].size`, `.fit_text` | A | used by Models and the switch panel |
| persona detail `carry` | B | `[{title, text}]` for "What the next model gets" |
| persona detail `limits` | B | `{facts, chars, chars_used}` for the fridge |
