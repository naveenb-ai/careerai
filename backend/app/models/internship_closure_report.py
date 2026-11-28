"""
app/models/internship_closure_report.py

Tracks individual user reports that a job listing's external application
page is no longer accepting applications. A unique constraint on
(internship_id, user_id) prevents one user from inflating the count.

The endpoint does NOT directly flip the internship inactive; it inserts
a row here and checks whether the quorum (REPORT_CLOSURE_QUORUM in
config) has been reached before deactivating the listing.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InternshipClosureReport(Base):
    __tablename__ = "internship_closure_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    internship_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("internships.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        # One report per (user, internship) — prevents count inflation.
        UniqueConstraint("internship_id", "user_id", name="uq_closure_report_user_internship"),
        # Fast lookup of all reports for a given internship.
        Index("idx_closure_report_internship", "internship_id"),
    )
