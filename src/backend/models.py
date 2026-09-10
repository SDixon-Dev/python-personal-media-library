# ==============================================================
# MODELS — SQLAlchemy ORM schema: the source-of-truth database tables
# ==============================================================

"""Database schema (SQLAlchemy ORM models).

Each class below is one table in the SQLite database. This is the single
source of truth for what data the app stores - everything else builds on
top of it:

  models.py (this file)   <- the tables themselves
        |
  schemas.py               <- Pydantic shapes for what the API accepts/returns
        |
  services/*.py            <- business logic that reads/writes these models
        |
  routers/*.py              <- HTTP endpoints that call the services

If you're new to SQLAlchemy: `Mapped[str]` means a required text column,
`Mapped[str | None]` means it can be NULL, and `relationship(...)` isn't a
real column - it's a convenience so Python code can write `film.editions`
and get a list of related Edition rows without writing SQL joins by hand.

Table layout, roughly in order of "distance" from the central Film table:
  Film                     - one row per film in the collection/watchlist
    Genre, CastMember,
    CrewMember, Cut         - simple one-to-many details of a film
    Edition                 - one row per physical disc (Blu-ray/DVD/...)
      EditionCut, EditionSound,
      EditionExtra           - one-to-many details of a single edition
  FilmHistory               - undo/audit log, deliberately independent of Film
"""

from __future__ import annotations

import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


# --------------------------------------------------------------
# The central table: one row per film
# --------------------------------------------------------------


class Film(Base):
    """A single film in the collection (or, if is_watchlist is True, on the
    wishlist instead). Everything else in this file hangs off this table."""

    __tablename__ = "films"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    title: Mapped[str] = mapped_column(String, nullable=False)
    # Precomputed key used purely for browse-view ordering (see
    # services/sort_title.py) - never shown to the user, only sorted on.
    sort_title: Mapped[str] = mapped_column(String, nullable=False, index=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    # Identifiers from external film databases, used to fetch details/ratings
    # and to detect "this film is already in your collection" when searching.
    tmdb_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True, index=True)
    imdb_id: Mapped[str | None] = mapped_column(String, nullable=True)

    # Ratings pulled from each external source, kept as separate columns
    # (rather than one generic "ratings" table) since there are only ever
    # these four sources and each has its own scale (IMDb /10, Rotten
    # Tomatoes %, Letterboxd /5, TMDB /10).
    rating_imdb: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating_rotten_tomatoes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating_letterboxd: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating_tmdb: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Personal rating, entered manually, always shown separately from the combined average.
    rating_user: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Average of whichever of imdb/rotten_tomatoes/letterboxd/tmdb are populated,
    # normalised to a 0-10 scale. Recomputed by services/ratings.py. Used for the
    # default "highest rated" sort so films are never penalised for a missing source.
    rating_combined: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)

    watched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    # True while the film is a wishlist entry (not yet bought/watched) rather
    # than an actual collection item. Watchlist films are excluded from the
    # main browse view by default. Promoting one (mark-watched or mark-bought)
    # flips this back to False, moving it into the regular collection.
    is_watchlist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    # User-editable ("added to the shelf on..."), distinct from the technical created_at audit column below.
    date_added: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)

    poster_path: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)

    # TMDB's "belongs_to_collection" name (e.g. "Alien Collection"), when the
    # film is part of a franchise. Drives the franchise-aware sort key below
    # so sequels group together in release order rather than scattering
    # alphabetically by their own subtitle.
    collection_name: Mapped[str | None] = mapped_column(String, nullable=True)

    # Future-proofing only: unused today, reserved for a locally ripped video file
    # so a streaming endpoint can be added later with no schema migration.
    media_file_path: Mapped[str | None] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    # These four are "one film has many of these" relationships. cascade=
    # "all, delete-orphan" means deleting a Film (or removing an item from
    # one of these lists in Python) deletes the matching rows too - you never
    # have to clean up genres/cast/crew/cuts by hand.
    genres: Mapped[list[Genre]] = relationship(
        back_populates="film", cascade="all, delete-orphan", order_by="Genre.name"
    )
    cast_members: Mapped[list[CastMember]] = relationship(
        back_populates="film", cascade="all, delete-orphan", order_by="CastMember.billing_order"
    )
    crew_members: Mapped[list[CrewMember]] = relationship(
        back_populates="film", cascade="all, delete-orphan", order_by="CrewMember.sort_order"
    )
    cuts: Mapped[list[Cut]] = relationship(back_populates="film", cascade="all, delete-orphan")
    editions: Mapped[list[Edition]] = relationship(back_populates="film", cascade="all, delete-orphan")


# --------------------------------------------------------------
# Simple per-film details
# --------------------------------------------------------------
# These three (plus Cut just below) are all "one film has many of these"
# tables. None of them are interesting on their own - they only make sense
# attached to a Film via the relationships declared above.


class Genre(Base):
    """One genre tag on a film (e.g. "Action"). A film can have several."""

    __tablename__ = "genres"
    __table_args__ = (UniqueConstraint("film_id", "name", name="uq_genre_per_film"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, index=True)

    film: Mapped[Film] = relationship(back_populates="genres")


class CastMember(Base):
    """One actor/character credit on a film, ordered by billing_order (who's
    listed first in the credits)."""

    __tablename__ = "cast_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    actor: Mapped[str] = mapped_column(String, nullable=False)
    character: Mapped[str | None] = mapped_column(String, nullable=True)
    billing_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    film: Mapped[Film] = relationship(back_populates="cast_members")


# Matches the role keys already used by main.py's crew parsing, plus the
# categories the current importer never populates but preserves if present.
CREW_ROLES = (
    "directors",
    "writers",
    "dop",
    "producers",
    "editors",
    "composers",
    "production_design",
    "grips",
    "miscellaneous",
)


class CrewMember(Base):
    """One non-acting credit on a film (director, writer, composer, ...).
    `role` is one of the CREW_ROLES strings above, not a separate table -
    it's just a plain string column, since the list of roles rarely changes."""

    __tablename__ = "crew_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    film: Mapped[Film] = relationship(back_populates="crew_members")


class Cut(Base):
    """A distinct version of the film itself - e.g. "Theatrical Cut" vs
    "Extended Cut" - each with its own runtime and BBFC rating. This is
    separate from Edition below: a Cut is about the FILM (what's on the
    disc), an Edition is about the DISC (which physical release you own).
    One edition can contain several cuts (see EditionCut)."""

    __tablename__ = "cuts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    runtime: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbfc: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    film: Mapped[Film] = relationship(back_populates="cuts")


# --------------------------------------------------------------
# Editions: one row per physical disc the user owns
# --------------------------------------------------------------


class Edition(Base):
    """One physical copy of a film - a specific Blu-ray/DVD/4K release, with
    its own packaging, region, disc count, etc. A film with both a DVD and a
    Blu-ray on the shelf has two Edition rows."""

    __tablename__ = "editions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)

    # Free text, not a DB enum, so a new format doesn't need a migration.
    # Values in practice: "Blu-ray", "DVD", "4K UHD Blu-ray".
    format: Mapped[str] = mapped_column(String, nullable=False, index=True)
    edition_name: Mapped[str] = mapped_column(String, nullable=False, default="Standard Edition")

    packaging: Mapped[str | None] = mapped_column(String, nullable=True)
    aspect_ratio: Mapped[str | None] = mapped_column(String, nullable=True)
    region: Mapped[str | None] = mapped_column(String, nullable=True)
    discs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    publisher: Mapped[str | None] = mapped_column(String, nullable=True)
    location: Mapped[str | None] = mapped_column(String, nullable=True)

    film: Mapped[Film] = relationship(back_populates="editions")
    cut_links: Mapped[list[EditionCut]] = relationship(
        back_populates="edition", cascade="all, delete-orphan"
    )
    sound: Mapped[list[EditionSound]] = relationship(
        back_populates="edition", cascade="all, delete-orphan"
    )
    extras: Mapped[list[EditionExtra]] = relationship(
        back_populates="edition", cascade="all, delete-orphan"
    )


class EditionCut(Base):
    """Junction table: which of the film's cuts this edition contains.

    Replaces the old Markdown schema's fragile by-name string list with a real FK.
    A "many-to-many" table like this is needed because a Cut (e.g. "Theatrical
    Cut") can appear on more than one Edition, and an Edition can include more
    than one Cut (e.g. a boxset disc with both Theatrical and Extended).
    """

    __tablename__ = "edition_cuts"
    __table_args__ = (UniqueConstraint("edition_id", "cut_id", name="uq_edition_cut"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    cut_id: Mapped[int] = mapped_column(ForeignKey("cuts.id", ondelete="CASCADE"), index=True)

    edition: Mapped[Edition] = relationship(back_populates="cut_links")
    cut: Mapped[Cut] = relationship()


class EditionSound(Base):
    """One audio track/format listed on an edition (e.g. "DTS-HD Master
    Audio 5.1 (English)"). Free text, not structured, since packaging
    wording varies too much to normalise cleanly."""

    __tablename__ = "edition_sound"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    value: Mapped[str] = mapped_column(String, nullable=False)

    edition: Mapped[Edition] = relationship(back_populates="sound")


class EditionExtra(Base):
    """One bonus feature listed on an edition (e.g. "Deleted Scenes",
    "Audio Commentary"). Same free-text approach as EditionSound above."""

    __tablename__ = "edition_extras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    value: Mapped[str] = mapped_column(String, nullable=False)

    edition: Mapped[Edition] = relationship(back_populates="extras")


# --------------------------------------------------------------
# Audit log: deliberately NOT linked to Film
# --------------------------------------------------------------


class FilmHistory(Base):
    """Backup/undo mechanism, replacing the old .backup-file-per-write approach.

    Every time a film or edition is edited or deleted, services/film_service.py
    saves a full JSON snapshot of the film here first. There is deliberately
    NO foreign key to films.id: a snapshot must survive the film row itself
    being hard-deleted (that's the whole point of an undo/audit log), so it
    just stores the plain `film_id` integer instead of a real relationship.
    """

    __tablename__ = "film_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tmdb_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String, nullable=False)  # "update" | "delete"
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, default=_now)
