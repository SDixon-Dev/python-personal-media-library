from __future__ import annotations

import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class Film(Base):
    __tablename__ = "films"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    title: Mapped[str] = mapped_column(String, nullable=False)
    sort_title: Mapped[str] = mapped_column(String, nullable=False, index=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    tmdb_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True, index=True)
    imdb_id: Mapped[str | None] = mapped_column(String, nullable=True)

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


class Genre(Base):
    __tablename__ = "genres"
    __table_args__ = (UniqueConstraint("film_id", "name", name="uq_genre_per_film"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, index=True)

    film: Mapped[Film] = relationship(back_populates="genres")


class CastMember(Base):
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
    __tablename__ = "crew_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    film: Mapped[Film] = relationship(back_populates="crew_members")


class Cut(Base):
    __tablename__ = "cuts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    runtime: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbfc: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    film: Mapped[Film] = relationship(back_populates="cuts")


class Edition(Base):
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
    """

    __tablename__ = "edition_cuts"
    __table_args__ = (UniqueConstraint("edition_id", "cut_id", name="uq_edition_cut"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    cut_id: Mapped[int] = mapped_column(ForeignKey("cuts.id", ondelete="CASCADE"), index=True)

    edition: Mapped[Edition] = relationship(back_populates="cut_links")
    cut: Mapped[Cut] = relationship()


class EditionSound(Base):
    __tablename__ = "edition_sound"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    value: Mapped[str] = mapped_column(String, nullable=False)

    edition: Mapped[Edition] = relationship(back_populates="sound")


class EditionExtra(Base):
    __tablename__ = "edition_extras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id", ondelete="CASCADE"), index=True)
    value: Mapped[str] = mapped_column(String, nullable=False)

    edition: Mapped[Edition] = relationship(back_populates="extras")


class FilmHistory(Base):
    """Backup/undo mechanism, replacing the old .backup-file-per-write approach.

    Deliberately has NO foreign key to films.id: a snapshot must survive the
    film row itself being hard-deleted.
    """

    __tablename__ = "film_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    film_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tmdb_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String, nullable=False)  # "update" | "delete"
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, default=_now)
