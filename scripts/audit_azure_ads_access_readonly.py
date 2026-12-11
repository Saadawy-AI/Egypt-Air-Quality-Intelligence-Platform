import shutil
import subprocess


def run(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=45)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as e:
        return 999, "", type(e).__name__


print("READ_ONLY_AZURE_ACCESS_CHECK")
rc, out, err = run(["az", "account", "list", "--query", "length(@)", "-o", "tsv"])
print("SUBSCRIPTION_COUNT:", out if rc == 0 else "UNAVAILABLE")
rc, out, err = run(["az", "keyvault", "list", "--query", "length(@)", "-o", "tsv"])
print("KEY_VAULT_COUNT:", out if rc == 0 else "UNAVAILABLE")
if rc != 0 and err:
    print("KEY_VAULT_ERROR_CLASS:", err.splitlines()[-1][:180])
print("DATABRICKS_CLI:", shutil.which("databricks") or "NOT_INSTALLED")
if shutil.which("databricks"):
    rc, out, err = run(["databricks", "version"])
    print("DATABRICKS_CLI_VERSION:", out[:120] if rc == 0 else "UNAVAILABLE")
print("CHECK_COMPLETE_NO_SECRET_VALUES_READ")
