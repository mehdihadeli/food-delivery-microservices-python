"""Business-rule evaluation."""

from platform_abstractions.domain import BusinessRule, BusinessRuleWithException
from platform_core.exceptions import BusinessRuleValidationException


def check_rule(rule: BusinessRule) -> None:
    """Raises when `rule` is broken.

    A rule that supplies its own exception raises that exception; any other broken rule
    raises `BusinessRuleValidationException`, carrying the rule's message and status.
    """
    if not rule.is_broken():
        return
    if isinstance(rule, BusinessRuleWithException):
        raise rule.exception
    raise BusinessRuleValidationException(rule)
