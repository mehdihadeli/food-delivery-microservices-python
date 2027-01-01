"""Resource attributes identifying the service in every signal."""

from opentelemetry.sdk.resources import Resource

from platform_opentelemetry.options import OpenTelemetryOptions


def build_resource(options: OpenTelemetryOptions) -> Resource:
    """service.name/version/instance.id plus the deployment environment (also as
    ``service.environment``, kept for dashboards built on the .NET building block)."""
    return Resource.create(
        {
            "service.name": options.resolved_service_name,
            "service.version": options.service_version,
            "service.instance.id": options.resolved_instance_id,
            "service.environment": options.environment,
            "deployment.environment.name": options.environment,
        }
    )
