"""The two signed-off CSV implementations shipped with the isolated application."""
import csv
import io


def plain_csv(rows):
    lines = [",".join(row) for row in rows]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8-sig")


def quoted_csv(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")
