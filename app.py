import streamlit as st
import pandas as pd
from unidecode import unidecode
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

st.set_page_config(page_title="Carto Solutions Déchets – Import Entreprises", layout="wide")

st.title("Carte interactive • Import de votre liste d'entreprises")

st.markdown("Chargez votre **Excel ou CSV** (avec les colonnes en français comme sur votre capture).")

# Column name normalization
def norm(s):
    return unidecode(str(s)).strip().lower()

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
    # try to match each internal field with a column from provided headers
    mapping = {}
    ncols = [norm(c) for c in cols]
    for internal, candidates in DEFAULT_MAP.items():
        for i, c in enumerate(ncols):
            if c in [norm(x) for x in candidates]:
                mapping[internal] = cols[i]
                break
    return mapping

@st.cache_data
def geocode_df(df, address_col, postal_col, city_col):
    geolocator = Nominatim(user_agent="carto-dechets-demo")
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)
    lats, lons = [], []
    for _, r in df.iterrows():
        adr_parts = []
        for col in [address_col, postal_col, city_col]:
            val = str(r.get(col, "")).strip()
            if val and val.lower() != "nan":
                adr_parts.append(val)
        query = ", ".join(adr_parts) + ", France"
        try:
            loc = geocode(query)
            if loc:
                lats.append(loc.latitude); lons.append(loc.longitude)
            else:
                lats.append(None); lons.append(None)
        except Exception:
            lats.append(None); lons.append(None)
    out = df.copy()
    out["lat"] = lats
    out["lon"] = lons
    return out

uploaded = st.file_uploader("Fichier (.xlsx ou .csv)", type=["xlsx","csv"])

if uploaded is not None:
    # Load file
    if uploaded.name.lower().endswith(".xlsx"):
        df_raw = pd.read_excel(uploaded)
    else:
        df_raw = pd.read_csv(uploaded)
    st.success(f"Fichier chargé : {uploaded.name} — {df_raw.shape[0]} lignes, {df_raw.shape[1]} colonnes.")
    st.write("Aperçu :", df_raw.head(20))

    # Column mapping
    st.subheader("2) Mappage des colonnes")
    guessed = guess_mapping(list(df_raw.columns))
    with st.expander("Vérifier / corriger le mappage", expanded=True):
        cols = list(df_raw.columns)
        c1, c2, c3 = st.columns(3)
        with c1:
            name_col = st.selectbox("Nom / Désignation", cols, index=cols.index(guessed.get("name", cols[0])) if "name" in guessed else 0)
            org_col = st.selectbox("Type d'organisme", cols, index=cols.index(guessed.get("org_type", cols[0])) if "org_type" in guessed else 0)
            waste_col = st.selectbox("Type de déchet", cols, index=cols.index(guessed.get("waste_type", cols[0])) if "waste_type" in guessed else 0)
        with c2:
            addr_col = st.selectbox("Adresse", cols, index=cols.index(guessed.get("address", cols[0])) if "address" in guessed else 0)
            cp_col = st.selectbox("Code Postal", cols, index=cols.index(guessed.get("postal_code", cols[0])) if "postal_code" in guessed else 0)
            city_col = st.selectbox("Commune / Ville", cols, index=cols.index(guessed.get("city", cols[0])) if "city" in guessed else 0)
        with c3:
            phone_col = st.selectbox("Téléphone (optionnel)", ["(aucune)"] + cols, index=(["(aucune)"]+cols).index(guessed.get("phone")) if guessed.get("phone") in cols else 0)
            site_col = st.selectbox("Site web (optionnel)", ["(aucune)"] + cols, index=(["(aucune)"]+cols).index(guessed.get("website")) if guessed.get("website") in cols else 0)
            notes_col = st.selectbox("Notes (optionnel)", ["(aucune)"] + cols, index=(["(aucune)"]+cols).index(guessed.get("notes")) if guessed.get("notes") in cols else 0)

    # Build normalized dataframe
    def pick(row, colname):
        return None if colname == "(aucune)" else row.get(colname)

    df = pd.DataFrame({
        "name": df_raw.apply(lambda r: r.get(name_col), axis=1),
        "org_type": df_raw.apply(lambda r: r.get(org_col), axis=1),
        "waste_types": df_raw.apply(lambda r: r.get(waste_col), axis=1),
        "address": df_raw.apply(lambda r: r.get(addr_col), axis=1),
        "postal_code": df_raw.apply(lambda r: r.get(cp_col), axis=1),
        "city": df_raw.apply(lambda r: r.get(city_col), axis=1),
        "phone": df_raw.apply(lambda r: pick(r, phone_col), axis=1),
        "website": df_raw.apply(lambda r: pick(r, site_col), axis=1),
        "notes": df_raw.apply(lambda r: pick(r, notes_col), axis=1),
    })

    st.subheader("3) Géocodage des adresses")
    do_geocode = st.checkbox("Géocoder (ajouter latitude/longitude) — nécessite Internet", value=True)
    if do_geocode:
        with st.spinner("Géocodage en cours (1 requête / seconde environ)..."):
            df_geo = geocode_df(df, addr_col, cp_col, city_col)
    else:
        df_geo = df.copy()
        df_geo["lat"] = None; df_geo["lon"] = None

    # Filters
    st.subheader("4) Filtres & carte")
    orgs = sorted([o for o in df_geo["org_type"].dropna().astype(str).unique() if o])
    wastes = sorted([w for w in df_geo["waste_types"].dropna().astype(str).unique() if w])
    sel_orgs = st.multiselect("Type d'organisme", orgs)
    sel_wastes = st.multiselect("Type de déchet", wastes)
    keyword = st.text_input("Mot-clé (nom, ville, CP...)")

    mask = pd.Series([True]*len(df_geo))
    if sel_orgs:
        mask &= df_geo["org_type"].astype(str).isin(sel_orgs)
    if sel_wastes:
        mask &= df_geo["waste_types"].astype(str).isin(sel_wastes)
    if keyword:
        kw = keyword.lower().strip()
        mask &= (
            df_geo["name"].astype(str).str.lower().str.contains(kw) |
            df_geo["city"].astype(str).str.lower().str.contains(kw) |
            df_geo["postal_code"].astype(str).str.contains(kw) |
            df_geo["address"].astype(str).str.lower().str.contains(kw)
        )

    filtered = df_geo[mask].copy()
    st.caption(f"{len(filtered)} résultat(s)")
    view = st.radio("Affichage", ["Carte","Liste"], horizontal=True)

    if view == "Carte":
        map_df = filtered.dropna(subset=["lat","lon"])
        if map_df.empty:
            st.warning("Aucune coordonnée disponible pour afficher la carte. Pensez à activer le géocodage.")
        else:
            st.map(map_df, latitude="lat", longitude="lon", size=60)

    for _, row in filtered.iterrows():
        with st.expander(f"{row['name']} • {row['org_type']} • {row['city']} {row['postal_code']}"):
            c1, c2, c3 = st.columns([2,2,1])
            with c1:
                st.markdown(f"**Adresse :** {row['address']}")
                st.markdown(f"**Ville :** {row['city']} {row['postal_code']}")
            with c2:
                if pd.notna(row.get("phone")) and str(row["phone"]).strip():
                    st.markdown(f"**Téléphone :** {row['phone']}")
                if pd.notna(row.get("website")) and str(row["website"]).strip():
                    st.markdown(f"**Site web :** [{row['website']}]({row['website']})")
            with c3:
                st.markdown("**Déchet :**")
                st.write(f"{row['waste_types']}")

    # Export
    csv_bytes = filtered.to_csv(index=False).encode("utf-8")
    st.download_button("Télécharger les résultats (CSV)", data=csv_bytes, file_name="entreprises_cartographie.csv", mime="text/csv")
else:
    st.info("👉 Importez votre fichier pour commencer. Exemple de colonnes attendues : **Déchet**, **Type d'organisme**, **Désignation**, **Adresse**, **Code Postal**, **Commune**, **Téléphone**.")

st.caption("Cette app prépare une carte interactive à partir de votre fichier (aucune donnée n'est envoyée côté serveur dans cette démo).")
