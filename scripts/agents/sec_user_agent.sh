# Source from the repository root. An explicit contact always wins.
case "${SEC_USER_AGENT:-}" in
    *[![:space:]]*) export SEC_USER_AGENT; return 0 ;;
esac
unset SEC_USER_AGENT
if [ -f .agents/state/sec_user_agent.sh ]; then
    . .agents/state/sec_user_agent.sh || { unset SEC_USER_AGENT; return 1; }
    case "${SEC_USER_AGENT:-}" in
        *[![:space:]]*) export SEC_USER_AGENT; return 0 ;;
    esac
fi

# Only the contact approved for this repository can opt in via Git config.
SEC_USER_AGENT="$(python3 - <<'PY'
import hashlib
import subprocess

approved = "39fe1f613e9f93a5a848cdeb1cbf1462f6d75934194f698002f754fc0cad019c"


def configured(key):
    result = subprocess.run(["git", "config", "--get", key], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ""


contact = configured("user.name") + " " + configured("user.email")
if hashlib.sha256(contact.encode()).hexdigest() != approved:
    raise SystemExit("No approved SEC contact. Set SEC_USER_AGENT or configure the local override.")
print(contact)
PY
)" || { unset SEC_USER_AGENT; return 1; }
export SEC_USER_AGENT
