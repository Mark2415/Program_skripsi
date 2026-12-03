"""Scrap hari libur Indonesia (Google Calendar) dan bangun tabel dim_date untuk periode yang dipilih pengguna.

Contoh:
  python scrap_libur.py                                 (ditanya mulai dan akhir)
  python scrap_libur.py --mulai 2024-09-01 --akhir 2026-12-31
  python scrap_libur.py --mulai 2025-01-01 --sampai-hari-ini
Keluaran: hasil/cuaca_baru/libur_idn.csv .
Keluaran ada di hasil/cuaca_baru/; unggah sendiri ke repo data bila ingin dipakai.
Periode bebas dan lokasi keluaran relatif terhadap folder proyek.
"""
import argparse
import csv
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from icalendar import Calendar

ICS_URL = "https://calendar.google.com/calendar/ical/en.indonesian%23holiday%40group.v.calendar.google.com/public/basic.ics"

# ============================================================
# HELPER: Konversi Gregorian → Hijriah (algoritma Kuwaiti)
# ============================================================
def gregorian_to_hijri(g_date: date) -> tuple[int, int, int]:
    """
    Mengembalikan (hijri_year, hijri_month, hijri_day).
    Menggunakan algoritma konversi umum berbasis Julian Day Number.
    """
    d, m, y = g_date.day, g_date.month, g_date.year
    if m < 3:
        y -= 1
        m += 12
    a = int(y / 100)
    b = 2 - a + int(a / 4)
    jd = int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524

    # JDN → Hijriah
    l  = jd - 1948440 + 10632
    n  = int((l - 1) / 10631)
    l  = l - 10631 * n + 354
    j  = (int((10985 - l) / 5316)) * (int((50 * l) / 17719)) + \
         (int(l / 5670)) * (int((43 * l) / 15238))
    l  = l - (int((30 - j) / 15)) * (int((17719 * j) / 50)) - \
         (int(j / 16)) * (int((15238 * j) / 43)) + 29
    hijri_month = int((24 * l) / 709)
    hijri_day   = l - int((709 * hijri_month) / 24)
    hijri_year  = 30 * n + j - 30

    return hijri_year, hijri_month, hijri_day

# ============================================================
# HELPER: Deteksi Is_Ramadan
# ============================================================
def is_ramadan(g_date: date) -> int:
    """Kembalikan 1 jika tanggal Gregorian jatuh di bulan Ramadan (bulan Hijriah ke-9)."""
    _, hijri_month, _ = gregorian_to_hijri(g_date)
    return 1 if hijri_month == 9 else 0

# ============================================================
# STEP 1: Ambil data hari libur dari Google Calendar
# ============================================================
def get_holidays(url: str) -> dict[date, str]:
    """
    Mengembalikan dict { tanggal: nama_event } untuk semua VEVENT di kalender.
    Jika ada lebih dari satu event di tanggal yang sama, nama digabung dengan ' / '.
    """
    print("Mengambil data libur dari Google Calendar...")
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    cal = Calendar.from_ical(response.content)

    holidays: dict[date, list[str]] = {}

    for component in cal.walk():
        if component.name == "VEVENT":
            dt = component.get("DTSTART").dt
            if hasattr(dt, 'date'):
                dt = dt.date()

            summary = str(component.get("SUMMARY", "")).strip()

            if dt not in holidays:
                holidays[dt] = []
            holidays[dt].append(summary)

    # Gabungkan nama jika ada lebih dari satu event per tanggal
    result = {d: " / ".join(names) for d, names in holidays.items()}
    print(f"Total hari libur ditemukan: {len(result)}")
    return result

# ============================================================
# STEP 2: Deteksi Joint Leave (Cuti Bersama) dari nama event
# ============================================================
JOINT_LEAVE_KEYWORDS = [
    "cuti bersama",
]

def is_joint_leave(holiday_name: str | None) -> int:
    """Kembalikan 1 jika nama event mengandung kata kunci cuti bersama."""
    if not holiday_name:
        return 0
    name_lower = holiday_name.lower()
    return 1 if any(kw in name_lower for kw in JOINT_LEAVE_KEYWORDS) else 0

# ============================================================
# STEP 3: Hitung Days_To / Days_After Lebaran
# ============================================================
def build_lebaran_map(
    holidays: dict[date, str], start: date, end: date
) -> dict[date, int]:
    """
    Mencari semua tanggal Idul Fitri (Hari Raya Idul Fitri / Lebaran) dalam rentang,
    lalu mengembalikan dict { tanggal: delta_hari } di mana nilai positif = hari setelah,
    nilai negatif = hari sebelum.
    Hanya tanggal dalam rentang ±30 hari dari Lebaran yang diisi.
    """
    lebaran_dates = []
    for d, name in holidays.items():
        if "idul fitri" in name.lower() or "lebaran" in name.lower():
            lebaran_dates.append(d)

    # Juga deteksi otomatis via Hijriah (1 Syawal)
    current = start
    while current <= end:
        _, hm, hd = gregorian_to_hijri(current)
        if hm == 10 and hd == 1:
            if current not in lebaran_dates:
                lebaran_dates.append(current)
        current += timedelta(days=1)

    lebaran_map: dict[date, int] = {}
    WINDOW = 30  # hari sebelum/sesudah yang diisi

    for lebaran in lebaran_dates:
        for delta in range(-WINDOW, WINDOW + 1):
            d = lebaran + timedelta(days=delta)
            if d < start or d > end:
                continue
            if d not in lebaran_map:
                lebaran_map[d] = delta  # negatif = sebelum, positif = sesudah

    return lebaran_map

# ============================================================
# STEP 4: Generate semua tanggal dalam rentang periode
# ============================================================
def generate_dates(
    start: date, end: date, holidays: dict[date, str]
) -> list[dict]:

    day_name_id = {
        0: "Senin", 1: "Selasa", 2: "Rabu",
        3: "Kamis", 4: "Jumat", 5: "Sabtu", 6: "Minggu"
    }
    month_name_id = {
        1: "Januari", 2: "Februari", 3: "Maret", 4: "April",
        5: "Mei", 6: "Juni", 7: "Juli", 8: "Agustus",
        9: "September", 10: "Oktober", 11: "November", 12: "Desember"
    }

    # Pre-compute lebaran map
    lebaran_map = build_lebaran_map(holidays, start, end)

    rows = []
    current = start
    while current <= end:
        weekday     = current.weekday()           # 0=Mon … 6=Sun
        day_of_week = weekday + 1                 # 1=Senin … 7=Minggu
        is_weekend  = 1 if weekday >= 5 else 0
        week_of_year = current.isocalendar()[1]
        quarter      = (current.month - 1) // 3 + 1

        holiday_name  = holidays.get(current, None)
        is_hol        = 1 if holiday_name is not None else 0
        joint_leave   = is_joint_leave(holiday_name)
        is_ram        = is_ramadan(current)

        # Lebaran delta
        delta = lebaran_map.get(current)
        days_to_lebaran    = -delta if (delta is not None and delta < 0) else None
        days_after_lebaran =  delta if (delta is not None and delta > 0) else None
        # Hari H Lebaran sendiri: days_to = 0 (bukan NULL)
        if delta == 0:
            days_to_lebaran    = 0
            days_after_lebaran = 0

        # Is_Payday: tanggal 25–31
        is_payday = 1 if current.day >= 25 else 0

        # Hijriah
        hijri_year, hijri_month, _ = gregorian_to_hijri(current)

        rows.append({
            "Date_Key"          : int(current.strftime("%Y%m%d")),
            "Full_Date"         : current.isoformat(),
            "Day_Of_Week"       : day_of_week,
            "Day_Name"          : day_name_id[weekday],
            "Is_Weekend"        : is_weekend,
            "Week_Of_Year"      : week_of_year,
            "Month"             : current.month,
            "Month_Name"        : month_name_id[current.month],
            "Quarter"           : quarter,
            "Year"              : current.year,
            "Is_Holiday"        : is_hol,
            "Holiday_Name"      : holiday_name,
            "Is_Joint_Leave"    : joint_leave,
            "Is_Ramadan"        : is_ram,
            "Days_To_Lebaran"   : days_to_lebaran,
            "Days_After_Lebaran": days_after_lebaran,
            "Is_Payday"         : is_payday,
            "Hijri_Month"       : hijri_month,
            "Hijri_Year"        : hijri_year,
        })

        current += timedelta(days=1)

    return rows

# ============================================================
# STEP 5: Preview & simpan ke CSV
# ============================================================
def save_to_csv(rows: list[dict], output_file: str):
    headers = [
        "Date_Key", "Full_Date", "Day_Of_Week", "Day_Name", "Is_Weekend",
        "Week_Of_Year", "Month", "Month_Name", "Quarter", "Year",
        "Is_Holiday", "Holiday_Name", "Is_Joint_Leave", "Is_Ramadan",
        "Days_To_Lebaran", "Days_After_Lebaran", "Is_Payday",
        "Hijri_Month", "Hijri_Year",
    ]

    # Preview
    print(f"\n{'='*90}")
    print(f" PREVIEW DIM_DATE (10 baris pertama dari {len(rows)} total)")
    print(f"{'='*90}")
    fmt = "{:<12} {:<14} {:<4} {:<9} {:<4} {:<4} {:<5} {:<9} {:<8} {:<8}"
    print(fmt.format(
        "Date_Key","Full_Date","DoW","Day_Name","Wknd","Hol",
        "Ramdn","HijriM","HijriY","Holiday_Name"
    ))
    print("-" * 90)
    for row in rows[:10]:
        hn = (row["Holiday_Name"] or "")[:25]
        print(fmt.format(
            row["Date_Key"], row["Full_Date"], row["Day_Of_Week"],
            row["Day_Name"], row["Is_Weekend"], row["Is_Holiday"],
            row["Is_Ramadan"], row["Hijri_Month"], row["Hijri_Year"], hn
        ))
    print(f"{'='*90}")
    print(f"... dan {len(rows) - 10} baris lainnya\n")

    # Tulis CSV
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    # Ringkasan
    total_holiday    = sum(1 for r in rows if r['Is_Holiday'] == 1)
    total_joint      = sum(1 for r in rows if r['Is_Joint_Leave'] == 1)
    total_weekend    = sum(1 for r in rows if r['Is_Weekend'] == 1)
    total_ramadan    = sum(1 for r in rows if r['Is_Ramadan'] == 1)
    total_payday     = sum(1 for r in rows if r['Is_Payday'] == 1)

    print(f"Total baris          : {len(rows)}")
    print(f"Total hari libur     : {total_holiday}")
    print(f"Total cuti bersama   : {total_joint}")
    print(f"Total hari weekend   : {total_weekend}")
    print(f"Total hari Ramadan   : {total_ramadan}")
    print(f"Total hari payday    : {total_payday}")
    print(f"File disimpan ke     : {output_file}")
    print("Selesai!")

# ============================================================
# MAIN : periode dipilih pengguna
# ============================================================
def tanya_tanggal(label, default=None):
    while True:
        t = input(f"{label} (YYYY-MM-DD){' [Enter = hari ini]' if default else ''}: ").strip()
        if not t and default:
            return default
        try:
            return datetime.strptime(t, "%Y-%m-%d").date()
        except ValueError:
            print("  Format salah. Contoh: 2026-01-31")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Scrap hari libur Indonesia untuk periode bebas")
    ap.add_argument("--mulai", help="YYYY-MM-DD")
    ap.add_argument("--akhir", help="YYYY-MM-DD")
    ap.add_argument("--sampai-hari-ini", action="store_true", help="akhir periode = hari ini")
    a = ap.parse_args()

    hari_ini = date.today()
    START_DATE = datetime.strptime(a.mulai, "%Y-%m-%d").date() if a.mulai else tanya_tanggal("Tanggal mulai")
    if a.sampai_hari_ini:
        END_DATE = hari_ini
    elif a.akhir:
        END_DATE = datetime.strptime(a.akhir, "%Y-%m-%d").date()
    else:
        END_DATE = tanya_tanggal("Tanggal akhir", default=hari_ini)
    if START_DATE > END_DATE:
        print("[GAGAL] Tanggal mulai setelah tanggal akhir."); sys.exit(1)

    OUTPUT_FILE = str((Path(__file__).resolve().parents[1] / "hasil" / "cuaca_baru") / "libur_idn.csv")
    print(f"Periode: {START_DATE} s/d {END_DATE}")
    try:
        holidays = get_holidays(ICS_URL)
    except requests.RequestException as e:
        print(f"[GAGAL] Tidak dapat mengambil kalender libur: {e}"); sys.exit(1)
    if holidays and END_DATE > max(holidays):
        print(f"[PERINGATAN] Kalender libur hanya memuat sampai {max(holidays)}; tanggal sesudahnya dianggap bukan libur.")
    rows = generate_dates(START_DATE, END_DATE, holidays)
    save_to_csv(rows, OUTPUT_FILE)
