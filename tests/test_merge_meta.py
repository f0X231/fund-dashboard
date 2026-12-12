from scraper.merge_meta import merge


def test_each_job_keeps_its_own_entries():
    base = {"updated_at": "2026-12-08T10:00:00+00:00", "data_date": "2026-12-07",
            "resume": {"daily": {"done": 100}, "weekly": {"done": 50}},
            "jobs": {"daily": {"n": 1}, "weekly": {"n": 1}}}
    ours = {"updated_at": "2026-12-09T02:00:00+00:00", "data_date": "2026-12-07",
            "resume": {"daily": {"done": 100}, "weekly": {"done": 900}},
            "jobs": {"daily": {"n": 1}, "weekly": {"n": 2}}}
    theirs = {"updated_at": "2026-12-08T22:30:00+00:00", "data_date": "2026-12-08",
              "resume": {"daily": {"done": 1877}, "weekly": {"done": 50}},
              "jobs": {"daily": {"n": 2}, "weekly": {"n": 1}}}
    out = merge(base, ours, theirs)
    assert out["resume"] == {"daily": {"done": 1877}, "weekly": {"done": 900}}
    assert out["jobs"] == {"daily": {"n": 2}, "weekly": {"n": 2}}
    assert out["updated_at"] == "2026-12-09T02:00:00+00:00"
    assert out["data_date"] == "2026-12-08"


def test_new_job_key_and_missing_base():
    out = merge({}, {"resume": {"weekly": {"done": 1}}}, {"resume": {"daily": {"done": 2}}})
    assert out == {"resume": {"daily": {"done": 2}, "weekly": {"done": 1}}}


def test_conflicting_scalar_takes_ours():
    assert merge({"fund_count": 1}, {"fund_count": 3}, {"fund_count": 2}) == {"fund_count": 3}
