```
 ███████╗██╗  ██╗ ██████╗ ██████╗ ██╗   ██╗███████╗
 ██╔════╝╚██╗██╔╝██╔═══██╗██╔══██╗██║   ██║██╔════╝
 █████╗   ╚███╔╝ ██║   ██║██║  ██║██║   ██║███████╗
 ██╔══╝   ██╔██╗ ██║   ██║██║  ██║██║   ██║╚════██║
 ███████╗██╔╝ ██╗╚██████╔╝██████╔╝╚██████╔╝███████║
 ╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═════╝  ╚═════╝ ╚══════╝
```

## Back up your ChatGPT data.

ChatGPT has a [built-in export](https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data), but it gives you a single bulk zip. Exodus gives you more control -- individual conversation JSON files, file attachments, and the ability to export active, archived, or both. It's a developer-friendly alternative for people who want granular access to their own data.

## Quick Start

Requires Python 3.9+.

```bash
pip install -r requirements.txt
python exodus_gui.py
```

Paste your token, click **Start Export**, done.

> The GUI needs Tkinter. If you get `ModuleNotFoundError: No module named 'tkinter'`:
> Ubuntu/Debian: `sudo apt install python3-tk` | macOS: `brew install python-tk` | Windows: reinstall Python from [python.org](https://www.python.org/downloads/) and check "tcl/tk and IDLE"

## Getting Your Token

1. Open [chatgpt.com](https://chatgpt.com) and log in
2. Press **F12** to open DevTools > **Network** tab
3. Type `conversation` in the filter bar
4. Click any conversation in the sidebar
5. Click a request starting with `conversation` (not `conversations`)
6. Open the **Headers** tab and find:

| Header | What to copy |
|---|---|
| `authorization` | Everything after `Bearer ` (starts with `eyJ...`) |
| `chatgpt-account-id` | The UUID value (optional) |
| `oai-device-id` | The UUID value (optional) |

> Header names show up in **lowercase** in most browsers. The token expires after a few hours -- just grab a fresh one and run exodus again. It picks up where it left off.

## CLI

```bash
python run.py --token "eyJ..."
python run.py --token "eyJ..." --archived-only
python run.py --token "eyJ..." --no-attachments
python run.py --token "eyJ..." --dry-run
```

| Option | Description |
|---|---|
| `--token` | Bearer token (or set `CHATGPT_TOKEN` env var) |
| `--account-id` | ChatGPT-Account-ID header |
| `--device-id` | OAI-Device-Id header |
| `--output-dir` | Output directory (default: `./output`) |
| `--no-attachments` | Skip file attachments |
| `--archived-only` | Only archived conversations |
| `--active-only` | Only active conversations |
| `--fresh` | Ignore existing checkpoint |
| `--dry-run` | List conversations without downloading |

## Output

```
output/
  conversations/
    active/          # Active conversation JSON files
    archived/        # Archived conversation JSON files
  attachments/
    {conv-id}/       # Downloaded files per conversation
  checkpoint.json    # Resume state
  index.json         # Conversation index
```

## Disclaimer

This software is provided for **educational and research purposes only**. It is unofficial, not affiliated with or endorsed by OpenAI, and uses undocumented internal APIs that may change at any time.

The author(s) assume **no liability** for any consequences arising from the use of this software. You are solely responsible for how you use it and for complying with any applicable terms of service or laws. Use at your own risk.

## License

GPL-3.0 -- see [LICENSE](LICENSE) for details.

---
