"""Category module dependency registration."""

from dishka import Provider, Scope, provide

from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.services.category_checker import SqlAlchemyCategoryChecker


class CategoriesProvider(Provider):
    checker_service = provide(SqlAlchemyCategoryChecker, scope=Scope.REQUEST)

    @provide(scope=Scope.REQUEST)
    def checker(self, checker: SqlAlchemyCategoryChecker) -> CategoryChecker:
        return checker
