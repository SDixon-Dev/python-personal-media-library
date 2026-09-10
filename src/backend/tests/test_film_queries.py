# ==============================================================
# TESTS — film_queries.build_film_query()
# ==============================================================

"""Tests for services/film_queries.py's build_film_query() - one test per
filter, each checking it narrows results correctly without needing the real
database (see the `session` fixture below, a throwaway in-memory SQLite DB
per test)."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base
from backend.models import Cut, CrewMember, Edition, EditionSound, Film
from backend.services.film_queries import build_film_query


@pytest.fixture
def session():
    """An isolated in-memory SQLite DB per test - never touches the real data file."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        yield db
    finally:
        db.close()


def _make_film(session, title):
    film = Film(title=title, sort_title=title.lower())
    session.add(film)
    session.flush()
    return film


def _make_edition(session, film, **fields):
    edition = Edition(film_id=film.id, format=fields.pop("format", "Blu-ray"), **fields)
    session.add(edition)
    session.flush()
    return edition


def test_director_filter_matches_named_director_only(session):
    film_a = _make_film(session, "Film A")
    session.add(CrewMember(film_id=film_a.id, role="directors", name="Jane Doe", sort_order=0))
    film_b = _make_film(session, "Film B")
    session.add(CrewMember(film_id=film_b.id, role="directors", name="John Smith", sort_order=0))
    session.commit()

    results = build_film_query(session, director="Jane Doe").all()
    assert [f.title for f in results] == ["Film A"]


def test_director_filter_ignores_non_director_crew_roles(session):
    film = _make_film(session, "Film A")
    session.add(CrewMember(film_id=film.id, role="writers", name="Jane Doe", sort_order=0))
    session.commit()

    results = build_film_query(session, director="Jane Doe").all()
    assert results == []


def test_aspect_ratio_prefix_matches_variable_ratio_edition(session):
    variable_film = _make_film(session, "Variable Ratio Film")
    _make_edition(session, variable_film, aspect_ratio="2.40:1 (variable, 1.78:1 in IMAX sequences)")
    plain_film = _make_film(session, "Plain Ratio Film")
    _make_edition(session, plain_film, aspect_ratio="1.85:1")
    session.commit()

    results = build_film_query(session, aspect_ratio="2.40:1").all()
    assert [f.title for f in results] == ["Variable Ratio Film"]


def test_sound_category_matches_multiple_phrasings(session):
    abbreviated = _make_film(session, "DTS-HD MA Film")
    e1 = _make_edition(session, abbreviated)
    session.add(EditionSound(edition_id=e1.id, value="DTS-HD MA 5.1 (English)"))

    spelled_out = _make_film(session, "DTS-HD Master Audio Film")
    e2 = _make_edition(session, spelled_out)
    session.add(EditionSound(edition_id=e2.id, value="DTS-HD Master Audio 5.1 (English)"))

    unrelated = _make_film(session, "Dolby Only Film")
    e3 = _make_edition(session, unrelated)
    session.add(EditionSound(edition_id=e3.id, value="Dolby Digital 5.1 (English)"))
    session.commit()

    results = build_film_query(session, sound_category="DTS-HD Master Audio").all()
    assert {f.title for f in results} == {"DTS-HD MA Film", "DTS-HD Master Audio Film"}


def test_three_d_filter_matches_only_3d_editions(session):
    three_d_film = _make_film(session, "3D Film")
    _make_edition(session, three_d_film, edition_name="Standard Edition (3D)")
    plain_film = _make_film(session, "Plain Film")
    _make_edition(session, plain_film, edition_name="Standard Edition")
    session.commit()

    results = build_film_query(session, three_d=True).all()
    assert [f.title for f in results] == ["3D Film"]


def test_runtime_bucket_boundaries(session):
    runtimes = {"89 min": 89, "90 min": 90, "91 min": 91, "120 min": 120, "121 min": 121, "150 min": 150, "151 min": 151}
    for title, runtime in runtimes.items():
        film = _make_film(session, title)
        session.add(Cut(film_id=film.id, name="Theatrical Edition", runtime=runtime))
    session.commit()

    under_1h30 = {f.title for f in build_film_query(session, runtime_bucket="under_1h30").all()}
    assert under_1h30 == {"89 min", "90 min"}

    bucket_1h30_2h = {f.title for f in build_film_query(session, runtime_bucket="1h30_2h").all()}
    assert bucket_1h30_2h == {"91 min", "120 min"}

    bucket_2h_2h30 = {f.title for f in build_film_query(session, runtime_bucket="2h_2h30").all()}
    assert bucket_2h_2h30 == {"121 min", "150 min"}

    over_2h30 = {f.title for f in build_film_query(session, runtime_bucket="over_2h30").all()}
    assert over_2h30 == {"151 min"}
