"""Staff and the person who approves their leave. Kepala kantor answers to nobody inside the office."""
PEOPLE = {
    "Ratna Dewi": {"role": "Kepala kantor", "approver": None},
    "Dimas Putra": {"role": "Staf keuangan", "approver": "Ratna Dewi"},
    "Lia Anggraini": {"role": "Staf gudang", "approver": "Dimas Putra"},
}
