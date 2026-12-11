from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from market_pipeline.persistence.models import (
    LogicalOffer,
    OfferObservation,
    PipelineRun,
    SourceProduct,
)


@dataclass(frozen=True, slots=True)
class RunOffer:
    product_title: str
    source_seller_id: str
    observed_at: datetime
    price: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class OfferHistoryEntry:
    product_title: str
    source_seller_id: str
    observed_at: datetime
    price: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class PipelineRunOffers:
    requested_external_product_id: int
    offers: tuple[RunOffer, ...]

    def __post_init__(self) -> None:
        if type(self.requested_external_product_id) is not int:
            raise TypeError(
                "requested_external_product_id must have type int"
            )
        if not isinstance(self.offers, tuple):
            raise TypeError("offers must be an instance of tuple")
        if not all(
            isinstance(offer, RunOffer)
            for offer in self.offers
        ):
            raise TypeError("offers must contain only RunOffer instances")


class SqlAlchemyOfferQuery:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _fetch_run_offers(
        self,
        run_filter: ColumnElement[bool],
    ) -> tuple[RunOffer, ...]:
        statement = select(
            SourceProduct.title,
            LogicalOffer.source_seller_id,
            OfferObservation.observed_at,
            OfferObservation.price,
            OfferObservation.currency,
        ).join(
            LogicalOffer,
            LogicalOffer.source_product_id == SourceProduct.id,
        ).join(
            OfferObservation,
            OfferObservation.logical_offer_id == LogicalOffer.id,
        ).where(
            run_filter,
        ).order_by(
            OfferObservation.price,
        )
        result_mappings = self._session.execute(statement).mappings().all()

        return tuple(
            RunOffer(
                product_title=result[SourceProduct.title],
                source_seller_id=result[LogicalOffer.source_seller_id],
                observed_at=result[OfferObservation.observed_at],
                price=result[OfferObservation.price],
                currency=result[OfferObservation.currency],
            )
            for result in result_mappings
        )

    def get_current_offers(
        self,
        source: str,
        external_product_id: int,
    ) -> tuple[RunOffer, ...]:
        latest_offers_statement = select(PipelineRun.id).where(
            PipelineRun.requested_source == source,
            PipelineRun.requested_external_product_id == external_product_id,
        ).order_by(
            PipelineRun.finished_at.desc(),
            PipelineRun.id.desc(),
        ).limit(1)
        run_filter = (
            OfferObservation.run_id
            == latest_offers_statement.scalar_subquery()
        )
        return self._fetch_run_offers(run_filter)

    def get_offers_for_run(self, run_id: int) -> PipelineRunOffers | None:
        statement = select(
            PipelineRun.requested_external_product_id
        ).where(
            PipelineRun.id == run_id
        )
        requested_external_product_id = self._session.scalars(
            statement
        ).one_or_none()
        if requested_external_product_id is None:
            return None

        run_filter = OfferObservation.run_id == run_id

        offers = self._fetch_run_offers(run_filter)

        return PipelineRunOffers(
            requested_external_product_id=requested_external_product_id,
            offers=offers,
        )

    def get_offer_history(
        self,
        source: str,
        external_product_id: int,
    ) -> tuple[OfferHistoryEntry, ...]:
        statement = select(
            SourceProduct.title,
            LogicalOffer.source_seller_id,
            OfferObservation.observed_at,
            OfferObservation.price,
            OfferObservation.currency,
        ).join(
            LogicalOffer,
            LogicalOffer.source_product_id == SourceProduct.id,
        ).join(
            OfferObservation,
            OfferObservation.logical_offer_id == LogicalOffer.id,
        ).where(
            SourceProduct.source == source,
            SourceProduct.external_product_id == external_product_id,
        ).order_by(
            OfferObservation.observed_at,
            OfferObservation.id,
        )

        result_mappings = self._session.execute(statement).mappings().all()

        return tuple(
            OfferHistoryEntry(
                product_title=result[SourceProduct.title],
                source_seller_id=result[LogicalOffer.source_seller_id],
                observed_at=result[OfferObservation.observed_at],
                price=result[OfferObservation.price],
                currency=result[OfferObservation.currency],
            )
            for result in result_mappings
        )
