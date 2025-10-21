"""
CLI: Convert an Excel/CSV file with French headers into a normalized CSV with lat/lon.
Usage:
    python import_from_excel.py input.xlsx output.csv
"""
import sys, pandas as pd
from unidecode import unidecode
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

def norm(s): return unidecode(str(s)).strip().lower()

DEFAULT_MAP = {
    "name": ["designation", "désignation", "nom", "raison sociale"],
    "org_type": ["type d'organisme", "type d’organisme", "organisme", "type"],
    "waste_type": ["dechet", "déchet", "type de dechet", "famille"],
    "address": ["adresse", "adresse postale"],
    "postal_code": ["code postal", "cp"],
    "city": ["commune", "ville"],
    "phone": ["telephone", "téléphone"],
    "website": ["site", "site web", "url"],
    "notes": ["notes", "commentaires", "remarque"]
}

def guess_mapping(cols):
    mapping = {}
    ncols = [norm(c) for c in cols]
    for internal, candidates in DEFAULT_MAP.items():
        for i, c in enumerate(ncols):
            if c in [norm(x) for x in candidates]:
                mapping[internal] = cols[i]; break
    return mapping

def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    input_path, output_path = sys.argv[1], sys.argv[2]
    if input_path.lower().endswith(".xlsx"):
        df_raw = pd.read_excel(input_path)
    else:
        df_raw = pd.read_csv(input_path)

    m = guess_mapping(list(df_raw.columns))

    def pick(row, key):
        col = m.get(key)
        return row.get(col) if col in df_raw.columns else None

    df = pd.DataFrame({
        "name": df_raw.apply(lambda r: pick(r, "name"), axis=1),
        "org_type": df_raw.apply(lambda r: pick(r, "org_type"), axis=1),
        "waste_types": df_raw.apply(lambda r: pick(r, "waste_type"), axis=1),
        "address": df_raw.apply(lambda r: pick(r, "address"), axis=1),
        "postal_code": df_raw.apply(lambda r: pick(r, "postal_code"), axis=1),
        "city": df_raw.apply(lambda r: pick(r, "city"), axis=1),
        "phone": df_raw.apply(lambda r: pick(r, "phone"), axis=1),
        "website": df_raw.apply(lambda r: pick(r, "website"), axis=1),
        "notes": df_raw.apply(lambda r: pick(r, "notes"), axis=1),
    })

    geolocator = Nominatim(user_agent="carto-dechets-cli")
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)
    lats, lons = [], []
    for _, r in df.iterrows():
        adr_parts = [str(r.get("address") or ""), str(r.get("postal_code") or ""), str(r.get("city") or "")]
        q = ", ".join([p for p in adr_parts if p and p.lower() != "nan"]) + ", France"
        try:
            loc = geocode(q)
            if loc:
                lats.append(loc.latitude); lons.append(loc.longitude)
            else:
                lats.append(None); lons.append(None)
        except Exception:
            lats.append(None); lons.append(None)
    df["lat"] = lats; df["lon"] = lons
    df.to_csv(output_path, index=False)
    print(f"Saved to {output_path} with {len(df)} rows.")

if __name__ == "__main__":
    main()
