# Portal Kantor Sejahtera

A small leave form for the Tara test kit. All people are fictional and nothing is stored after a restart.

- `server.py` answers requests. `python server.py` starts it on the port in `PORT` (5102 when empty).
- `cuti/requests.py` checks and stores a request, `cuti/receipt.py` writes the confirmation and `cuti/people.py` lists the staff.
- A request without a reason is refused on purpose. That is an office rule.
- Run the tests with `python -m unittest discover tests`.
