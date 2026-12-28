from pathlib import Path

from streamlit.testing.v1 import AppTest

from ghostelo.charts import categories, flow_data
from ghostelo.evidence import evidence, ratings
from ghostelo.service import Config, launch


def test_saved_chart_provenance(tmp_path):
    r = launch(Config(), tmp_path / "db")
    f = r.forward
    rows, _ = flow_data(categories(f))
    assert len(rows) == 7
    assert all(x["Prior game"] for x in ratings(f.steps) if x["Pre"] is not None)
    assert len(evidence(r.backward, r.backward.direct)) == 14


def test_streamlit_offline():
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=20).run()
    assert not app.exception
    for name in ["Network", "My ancestry", "Timeline", "Forecast", "Sensitivity", "Game log"]:
        app.radio(key="nav").set_value(name).run()
        assert not app.exception
