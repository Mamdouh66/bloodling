"""Create matching spreadsheet tuning inputs. Requires xlsxwriter."""
import argparse
import csv
import datetime as dt
from pathlib import Path
from zipfile import ZipFile

import xlsxwriter


def generate(folder: Path, rows: int) -> None:
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / "mixed.xlsx"
    with xlsxwriter.Workbook(path, {"tmpdir": str(folder)}) as workbook, (
        folder / "mixed.csv"
    ).open("w", newline="", encoding="utf-8") as stream:
        sheet = workbook.add_worksheet("Sales")
        date = workbook.add_format({"num_format": "yyyy-mm-dd"})
        writer = csv.writer(stream, lineterminator="\n")
        headers = ["Order", "Date", "Customer", "City", "Item", "Quantity", "Price",
                   "Discount", "Shipping", "Total"]
        sheet.write_row(0, 0, headers)
        writer.writerow(headers)
        for i in range(1, rows):
            day = dt.date(2021, 1, 1) + dt.timedelta(days=i % 1826)
            price = (i * 109 % 120000) / 100
            qty, discount, shipping = 1 + i % 30, (i % 5) / 20, i % 23
            row = [i, day, f"Customer {i % 10000}", ("Riyadh", "Tokyo", "Paris")[i % 3],
                   f"Item {i % 400}", qty, price, discount, shipping,
                   round(qty * price * (1 - discount) + shipping, 2)]
            sheet.write_row(i, 0, row)
            sheet.write_datetime(i, 1, day, date)
            writer.writerow(row)
    with ZipFile(path) as book:
        size = book.getinfo("xl/worksheets/sheet1.xml").file_size
    print(f"{rows} rows x 10 columns, {size} bytes of sheet XML")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--rows", type=int, default=100_000)
    args = parser.parse_args()
    generate(args.folder, args.rows)
