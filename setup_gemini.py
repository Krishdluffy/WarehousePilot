"""Private local setup for the original Windows workstation."""
from getpass import getpass
from assistant_api import keyfile, gemini_plan
from cloud import crypt

if __name__ == "__main__":
    print("Local Gemini setup. Only a sample route question will be sent to Google to test the key.")
    key = getpass("Paste your Gemini API key (hidden), then press Enter: ").strip()
    if not key:
        raise SystemExit("Cancelled")
    try:
        intent = gemini_plan("Cheapest route from Mumbai to Rotterdam avoiding Suez", key)
        if intent.task != "route":
            raise ValueError()
    except Exception:
        raise SystemExit("Gemini test failed. Check your key, model access and quota. No changes made.")
    keyfile.parent.mkdir(exist_ok=True,parents=True)
    keyfile.write_bytes(crypt(key.encode(),"Protect"))
    print("Gemini enabled locally. Refresh the assistant page.")
