"""Painel Streamlit do Radar de vagas.

Rode a partir da raiz do repositório:

    streamlit run app/dashboard.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from radar_vagas.criteria import load_criteria  # noqa: E402
from radar_vagas.pipeline import save_sample  # noqa: E402
from radar_vagas.store import JobQuery, connect, count_jobs, query_jobs  # noqa: E402

CRITERIA_PATH = ROOT / "config" / "criteria.yaml"
SAMPLE_PATH = ROOT / "data" / "sample_jobs.json"
DB_PATH = ROOT / "data" / "radar.db"

WORK_LABELS = {
    "remote": "Remoto",
    "hybrid": "Híbrido",
    "onsite": "Presencial",
    "unknown": "Não informado",
}
SENIORITY_LABELS = {
    "intern": "Estágio",
    "junior": "Júnior",
    "mid": "Pleno",
    "senior": "Sênior",
    "lead": "Liderança",
    "unknown": "Não informada",
}
BREAKDOWN_LABELS = {
    "areas": "áreas",
    "work_model": "modelo",
    "seniority": "senioridade",
    "salary": "salário",
    "location": "local",
}
WORK_ORDER = ["remote", "hybrid", "onsite", "unknown"]
SCORE_BINS = [(0, 20), (21, 40), (41, 60), (61, 80), (81, 100)]


def main() -> None:
    st.set_page_config(page_title="Radar de vagas", page_icon="📡", layout="wide")
    _css()
    criteria = load_criteria(CRITERIA_PATH)
    _ensure_database()

    st.title("Radar de vagas")
    st.caption(
        "Vagas classificadas para quem busca o primeiro passo em Python, dados, automação e IA."
    )

    conn = connect(DB_PATH)
    try:
        sources = [row["source"] for row in conn.execute("SELECT DISTINCT source FROM jobs ORDER BY source")]
        area_labels = {rule.key: rule.label for rule in criteria.areas}
        with st.sidebar:
            st.header("Filtros")
            text = st.text_input("Busca", placeholder="Python, Santos, empresa...")
            selected_areas = st.multiselect(
                "Área",
                options=list(area_labels),
                format_func=lambda key: area_labels[key],
                placeholder="Todas as áreas",
            )
            work_model = st.selectbox(
                "Modelo de trabalho",
                options=["todos", *WORK_ORDER],
                format_func=lambda key: "Todos" if key == "todos" else WORK_LABELS[key],
            )
            seniority = st.selectbox(
                "Senioridade",
                options=["todas", "intern", "junior", "mid", "senior", "lead", "unknown"],
                format_func=lambda key: "Todas" if key == "todas" else SENIORITY_LABELS[key],
            )
            min_score = st.slider("Nota mínima", min_value=0, max_value=100, value=0, step=5)
            salary_only = st.checkbox("Somente com salário informado")
            source = st.selectbox(
                "Fonte",
                options=["todas", *sources],
                format_func=lambda key: "Todas" if key == "todas" else _source_label(key),
            )
            st.divider()
            with st.expander("Como a nota é calculada", expanded=False):
                st.markdown(
                    "A nota vai de 0 a 100 e sai do arquivo `config/criteria.yaml`.\n\n"
                    f"- Áreas (teto {criteria.area_cap}): "
                    + ", ".join(f"{rule.label} +{rule.points}" for rule in criteria.areas)
                    + "\n"
                    "- Modelo: "
                    + ", ".join(f"{WORK_LABELS[k]} +{criteria.work_model_points[k]}" for k in WORK_ORDER)
                    + "\n"
                    "- Senioridade: estágio/júnior +"
                    f"{criteria.seniority_points['junior']}, pleno +{criteria.seniority_points['mid']}, "
                    f"sênior +{criteria.seniority_points['senior']}, liderança +{criteria.seniority_points['lead']}\n"
                    f"- Salário publicado (com número): +{criteria.salary_points}\n"
                    f"- Local compatível (Brasil, Santos, LATAM, worldwide...): +{criteria.location_points}"
                )
            if st.button("Recarregar amostra offline"):
                save_sample(DB_PATH, SAMPLE_PATH, CRITERIA_PATH, reset=True)
                st.rerun()

        rows = query_jobs(
            conn,
            JobQuery(
                text=text,
                areas=tuple(selected_areas),
                work_model=None if work_model == "todos" else work_model,
                seniority=None if seniority == "todas" else seniority,
                min_score=min_score,
                salary_only=salary_only,
                source=None if source == "todas" else source,
            ),
        )
        records = [_record(row, area_labels) for row in rows]
        using_sample = sources == ["sample"]
        if using_sample:
            st.info(
                "Mostrando a amostra fictícia, sem chamar a internet. "
                "Para vagas reais: `radar collect` (API pública da Remotive).",
                icon="📦",
            )
        elif "remotive" in sources:
            st.caption(
                "Vagas com fonte Remotive vêm da API pública e abrem no anúncio original. "
                "Fonte: [Remotive](https://remotive.com)."
            )

        _metrics(records)
        _charts(records, area_labels)
        _table(records)
    finally:
        conn.close()


def _ensure_database() -> None:
    if not DB_PATH.exists():
        save_sample(DB_PATH, SAMPLE_PATH, CRITERIA_PATH, reset=True)
        return
    conn = connect(DB_PATH)
    try:
        empty = count_jobs(conn) == 0
    finally:
        conn.close()
    if empty:
        save_sample(DB_PATH, SAMPLE_PATH, CRITERIA_PATH, reset=True)


def _record(row, area_labels: dict[str, str]) -> dict:
    areas = json.loads(row["areas_json"])
    breakdown = json.loads(row["breakdown_json"])
    return {
        "Nota": int(row["score"]),
        "Por que": _explain(breakdown),
        "Vaga": row["title"],
        "Empresa": row["company"],
        "Modelo": WORK_LABELS.get(row["work_model"], row["work_model"]),
        "Senioridade": SENIORITY_LABELS.get(row["seniority"], row["seniority"]),
        "Áreas": ", ".join(area_labels.get(area, area) for area in areas) or "—",
        "Salário": row["salary_text"] or "—",
        "Local": row["location"] or "—",
        "Fonte": _source_label(row["source"]),
        "Link": row["url"],
        "_work": row["work_model"],
        "_areas": areas,
        "_score": int(row["score"]),
        "_junior": row["seniority"] in {"junior", "intern"},
    }


def _explain(breakdown: dict) -> str:
    parts = []
    for key, label in BREAKDOWN_LABELS.items():
        if key in breakdown:
            parts.append(f"{label} {int(breakdown[key]):+d}")
    return " · ".join(parts)


def _metrics(records: list[dict]) -> None:
    total = len(records)
    avg = round(sum(item["_score"] for item in records) / total) if total else 0
    flexible = sum(1 for item in records if item["_work"] in {"remote", "hybrid"})
    junior = sum(1 for item in records if item["_junior"])
    flex_pct = round(100 * flexible / total) if total else 0
    junior_pct = round(100 * junior / total) if total else 0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Vagas no filtro", total)
    c2.metric("Nota média", avg)
    c3.metric("Remoto ou híbrido", f"{flex_pct}%")
    c4.metric("Júnior ou estágio", f"{junior_pct}%")


def _charts(records: list[dict], area_labels: dict[str, str]) -> None:
    st.subheader("Panorama")
    left, mid, right = st.columns(3)
    with left:
        st.markdown("**Por área**")
        counts: dict[str, int] = {}
        for item in records:
            for area in item["_areas"]:
                counts[area] = counts.get(area, 0) + 1
        area_rows = [
            {"Área": area_labels.get(key, key), "Vagas": total}
            for key, total in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
        ]
        _bar(area_rows, "Área", "Vagas", "#0F6E6E", [row["Área"] for row in area_rows])
    with mid:
        st.markdown("**Por modelo de trabalho**")
        work_rows = []
        for key in WORK_ORDER:
            total = sum(1 for item in records if item["_work"] == key)
            if total:
                work_rows.append({"Modelo": WORK_LABELS[key], "Vagas": total})
        _bar(
            work_rows,
            "Modelo",
            "Vagas",
            "#C46B3A",
            [WORK_LABELS[key] for key in WORK_ORDER],
        )
    with right:
        st.markdown("**Distribuição da nota**")
        bins = []
        for low, high in SCORE_BINS:
            total = sum(1 for item in records if low <= item["_score"] <= high)
            bins.append({"Faixa": f"{low}–{high}", "Vagas": total})
        _bar(bins, "Faixa", "Vagas", "#2457A6", [row["Faixa"] for row in bins])


def _bar(rows: list[dict], x_field: str, y_field: str, color: str, sort: list[str]) -> None:
    if not rows:
        st.caption("Nada para mostrar com esses filtros.")
        return
    frame = pd.DataFrame(rows)
    chart = (
        alt.Chart(frame)
        .mark_bar(color=color, cornerRadiusEnd=3)
        .encode(
            x=alt.X(x_field, type="nominal", sort=sort, title=None, axis=alt.Axis(labelAngle=-35)),
            y=alt.Y(y_field, type="quantitative", title=None),
            tooltip=[
                alt.Tooltip(x_field, type="nominal"),
                alt.Tooltip(y_field, type="quantitative"),
            ],
        )
        .properties(height=240)
    )
    st.altair_chart(chart, use_container_width=True)


def _table(records: list[dict]) -> None:
    st.subheader("Vagas")
    if not records:
        st.warning("Nenhuma vaga passou pelos filtros. Afrouxe a nota mínima ou limpe a busca.")
        return
    visible = [{key: item[key] for key in item if not key.startswith("_")} for item in records]
    st.dataframe(
        visible,
        width="stretch",
        hide_index=True,
        column_config={
            "Nota": st.column_config.NumberColumn("Nota", format="%d"),
            "Link": st.column_config.LinkColumn("Anúncio", display_text="abrir"),
            "Por que": st.column_config.TextColumn("Por que essa nota", width="medium"),
        },
    )
    st.caption(
        "A amostra usa empresas e anúncios fictícios. "
        "Na coleta ao vivo, o link abre a vaga na Remotive, que é a fonte creditada."
    )


def _source_label(source: str) -> str:
    if source == "sample":
        return "Amostra"
    if source == "remotive":
        return "Remotive"
    return source


def _css() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
        div[data-testid="stMetric"] {
            background: #ffffff;
            border: 1px solid #d7e4e4;
            border-radius: 12px;
            padding: 0.55rem 0.8rem 0.4rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
else:
    main()
