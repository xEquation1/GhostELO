from dataclasses import replace

from ghostelo.service import Config, launch, sensitivity


def test_replay_limits_and_no_network(tmp_path):
    db = tmp_path / "unused.sqlite"
    report = launch(Config(), db)
    assert report.forward.requests == 33 and report.backward_used == 4
    assert not db.exists() and not report.statuses
    cfg = replace(Config(), forward_limit=3, backward_limit=1)
    report = launch(cfg, db)
    assert report.forward.stopped and report.backward.stopped
    assert report.backward_used == 1
    assert len(report.forward.steps) == 3 and report.forward.total == report.forward.seed.rating
    assert len(sensitivity(cfg, [1, 10], [3, 40], db)) == 4


def test_roles_and_assumptions(tmp_path):
    x = launch(Config.demo(), tmp_path / "db")
    assert len(x.assumptions) == 4 and x.forward.burned == 5
    assert x.backward.current == 110
