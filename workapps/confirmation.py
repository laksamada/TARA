"""Developer-reviewed candidate release. Promotion requires a separate operator."""
def confirmed(result):
    reference = result["request_id"]
    if not reference or result["state"] != "SAVED":
        raise ValueError("Unconfirmed submission")
    return f"Pengajuan {reference} tersimpan."
