"""Generate synthetic sample invoices (fictional companies and data) into samples/.

Usage: python scripts/make_samples.py
"""

from dataclasses import dataclass, field
from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path(__file__).resolve().parent.parent / "samples"


@dataclass
class Sample:
    filename: str
    supplier: str
    address: str
    title: str
    meta: list[tuple[str, str]]
    items: list[tuple[str, str]]
    totals: list[tuple[str, str]]
    footer: list[str] = field(default_factory=list)
    purpose: str = ""


SAMPLES = [
    Sample(
        filename="rechnung-ok-buerobedarf.pdf",
        supplier="Elbtal Bürobedarf GmbH",
        address="Musterstraße 12, 01067 Dresden",
        title="Rechnung",
        meta=[
            ("Rechnungsnummer:", "RE-2026-0412"),
            ("Rechnungsdatum:", "01.12.2026"),
            ("Fällig am:", "31.12.2026"),
        ],
        items=[
            ("Druckerpapier A4, 10 Kartons", "420,00 EUR"),
            ("Toner schwarz, 4 Stück", "580,00 EUR"),
        ],
        totals=[
            ("Nettobetrag", "1.000,00 EUR"),
            ("MwSt 19 %", "190,00 EUR"),
            ("Gesamtbetrag", "1.190,00 EUR"),
        ],
        footer=["USt-IdNr.: DE000000000 (fiktiv)", "Bankverbindung: Beispielbank, IBAN fiktiv"],
        purpose="Complete and consistent; expected status: ready for review.",
    ),
    Sample(
        filename="rechnung-fehler-summe.pdf",
        supplier="Saxonia IT-Service UG",
        address="Beispielweg 3, 01069 Dresden",
        title="Rechnung",
        meta=[
            ("Rechnungsnummer:", "SIT-77-2026"),
            ("Rechnungsdatum:", "15.11.2026"),
            ("Fällig am:", "15.12.2026"),
        ],
        items=[("Wartungsvertrag November", "250,00 EUR")],
        totals=[
            ("Nettobetrag", "250,00 EUR"),
            ("MwSt 19 %", "47,50 EUR"),
            ("Gesamtbetrag", "307,50 EUR"),
        ],
        purpose="Gross amount does not equal net + tax; expected status: needs review.",
    ),
    Sample(
        filename="rechnung-ohne-nummer.pdf",
        supplier="Kaffeerösterei Neustadt OHG",
        address="Alaunstraße 99, 01099 Dresden",
        title="Rechnung",
        meta=[("Rechnungsdatum:", "02.12.2026")],
        items=[("Kaffeebohnen, 5 kg", "100,00 EUR")],
        totals=[
            ("Nettobetrag", "100,00 EUR"),
            ("MwSt 7 %", "7,00 EUR"),
            ("Gesamtbetrag", "107,00 EUR"),
        ],
        purpose="Invoice number missing; expected status: needs review.",
    ),
    Sample(
        filename="invoice-ok-uk.pdf",
        supplier="Northwind Consulting Ltd",
        address="1 Example Lane, London (fictional)",
        title="Invoice",
        meta=[
            ("Invoice No.:", "NW-2026-118"),
            ("Invoice Date:", "2026-12-05"),
            ("Due Date:", "2027-01-04"),
        ],
        items=[("Process analysis workshop", "1,500.00 GBP")],
        totals=[("Subtotal", "1,500.00 GBP"), ("VAT 20%", "300.00 GBP"), ("Total", "1,800.00 GBP")],
        footer=["VAT ID: GB000000000 (fictional)"],
        purpose="English format with thousands separators; expected status: ready for review.",
    ),
]


def render(sample: Sample, path: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_creator("SmartDoc AI sample generator")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, sample.supplier, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 6, sample.address, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, sample.title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    for label, value in sample.meta:
        pdf.cell(45, 6, label)
        pdf.cell(0, 6, value, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(130, 7, "Position" if sample.title == "Rechnung" else "Item", border="B")
    pdf.cell(
        0,
        7,
        "Betrag" if sample.title == "Rechnung" else "Amount",
        border="B",
        align="R",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", size=10)
    for description, amount in sample.items:
        pdf.cell(130, 7, description)
        pdf.cell(0, 7, amount, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    for index, (label, value) in enumerate(sample.totals):
        last = index == len(sample.totals) - 1
        pdf.set_font("Helvetica", "B" if last else "", 10)
        pdf.cell(130, 7, label, align="R")
        pdf.cell(0, 7, value, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(12)
    pdf.set_font("Helvetica", size=8)
    for line in [*sample.footer, "Synthetic sample document - fictional company and data."]:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    lines = [
        "# Sample documents",
        "",
        "Synthetic invoices with fictional companies, generated by `scripts/make_samples.py`.",
        "",
        "| File | Purpose |",
        "|---|---|",
    ]
    for sample in SAMPLES:
        render(sample, OUT_DIR / sample.filename)
        lines.append(f"| `{sample.filename}` | {sample.purpose} |")
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n")
    print(f"Wrote {len(SAMPLES)} samples to {OUT_DIR}")


if __name__ == "__main__":
    main()
