from market_pipeline.persistence.queries import (
    RunOffer,
)

from market_pipeline.normalization.models import (
    NormalizedCheapSharkStoreCatalog,
)

from market_pipeline.presentation.models import OfferReportRow


class CheapSharkOffersPresenter:
    def present(
        self,
        current_offers: tuple[RunOffer, ...],
        catalog: NormalizedCheapSharkStoreCatalog,
    ) -> tuple[OfferReportRow, ...]:
        store_names_by_id = {}
        for store in catalog.stores:
            store_names_by_id[store.store_id] = store.store_name

        report_rows: list[OfferReportRow] = []
        for offer in current_offers:
            report_row = OfferReportRow(
                product_title=offer.product_title,
                store_name=(
                    store_names_by_id.get(
                        offer.source_seller_id,
                        f"Unknown store ({offer.source_seller_id})",
                    )
                ),
                price=offer.price,
                currency=offer.currency,
                observed_at=offer.observed_at,
            )
            report_rows.append(report_row)

        return tuple(report_rows)
