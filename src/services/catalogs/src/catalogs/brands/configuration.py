"""Brand module dependency registration."""

from dishka import Provider, Scope, provide

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.services.brand_checker import SqlAlchemyBrandChecker


class BrandsProvider(Provider):
    checker_service = provide(SqlAlchemyBrandChecker, scope=Scope.REQUEST)

    @provide(scope=Scope.REQUEST)
    def checker(self, checker: SqlAlchemyBrandChecker) -> BrandChecker:
        return checker
