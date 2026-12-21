"""Read the protected column contract of the blank register. Never evaluate formulas or visit URLs."""
from pathlib import Path
import argparse
import csv
from datetime import date, timedelta
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from atlas.intake import Invalid, clean_listings
from atlas.config import MANUAL, ROOT
from atlas.geo import Geography

NS="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
HEADERS=["İlan No","İlan Tarihi","Collected on","Listing URL","Longitude (°E)","Latitude (°N)",
         "İmar Durumu","Area (m²)","Fiyat (TL)","KAKS (Emsal)","Gabari (m)","Tapu Durumu",
         "Kimden","Location method","Accuracy (m)"]


def read_rows(path):
    with ZipFile(path) as book:
        if sum(i.file_size for i in book.infolist())>24_000_000:
            raise Invalid("Unexpected workbook size. Use an unmodified template.")
        def xml(member):
            data=book.read(member)
            if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
                raise Invalid("Unexpected XML in the workbook.")
            return ET.fromstring(data)
        desc=xml("xl/workbook.xml")
        sheets=desc.find(NS+"sheets")
        if len(sheets)!=1 or sheets[0].attrib["name"]!="Listings":
            raise Invalid("Use the supplied single-sheet Listings register.")
        props=desc.find(NS+"workbookPr")
        if props is not None and props.get("date1904") in ("true","1"):
            raise Invalid("Use the supplied Excel 1900 date system.")
        shared=[]
        if "xl/sharedStrings.xml" in book.namelist():
            shared=["".join(t.text or "" for t in v.iter(NS+"t")) for v in xml("xl/sharedStrings.xml")]
        sheet=xml("xl/worksheets/sheet1.xml")
    records=[]
    found=False
    for row in sheet.iter(NS+"row"):
        n=int(row.get("r"))
        if n<10:
            continue
        raw={}
        for c in row.findall(NS+"c"):
            col=c.get("r").rstrip("1234567890")
            if len(col)!=1 or not "B"<=col<="P":
                continue
            if c.find(NS+"f") is not None:
                raise Invalid(f"Cell {col}{n} is a formula. Paste plain values into the input fields.")
            v=c.findtext(NS+"v","")
            kind=c.get("t","n")
            if kind=="s":
                v=shared[int(v)]
            if kind=="inlineStr":
                v="".join(t.text or "" for t in c.iter(NS+"t"))
            if v and kind in ("e","b"):
                raise Invalid(f"Unexpected value in {col}{n}.")
            if col in ("C","D") and n>10 and v and kind=="n":
                try:
                    v=(date(1899,12,30)+timedelta(days=int(float(v)))).isoformat()
                except (ValueError,OverflowError):
                    raise Invalid(f"Check the date in {col}{n}.") from None
            raw[col]=v.strip()
        rowvals=[raw.get(c,"") for c in "BCDEFGHIJKLMNOP"]
        if n==10:
            found=(rowvals==HEADERS)
            if not found:
                raise Invalid("The input columns changed. Use the original field order and labels.")
        elif any(rowvals):
            if n>510:
                raise Invalid("Extra values after row 510. Use the CSV workflow for larger cohorts.")
            records.append(dict(zip(MANUAL,rowvals)))
    if not found:
        raise Invalid("Header row 10 missing.")
    return records


def convert(book,output,geo):
    if output.resolve().is_relative_to(ROOT.resolve()):
        raise Invalid("Keep private CSV files outside the repository.")
    records=read_rows(book)
    if not records:
        raise Invalid("No listings entered yet. Fill rows 11–510 in your private copy.")
    checked=clean_listings(records,geo,private=True)
    span=(date.fromisoformat(checked.collected_on.max())-date.fromisoformat(checked.collected_on.min())).days
    if span>62:
        raise Invalid("Collection window exceeds the project limit of 62 elapsed days.")
    with output.open("x",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=MANUAL)
        writer.writeheader()
        writer.writerows(records)
    print(f"Validated {len(checked)} rows, {span} elapsed collection days. {max(0,300-len(checked))} more required for the minimum.")
    return checked


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("workbook",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    try:
        convert(args.workbook,args.output,Geography())
    except FileExistsError:
        parser.error("Choose a new output filename. Previously exported data was preserved.")
    except Invalid as e:
        parser.error(str(e))
