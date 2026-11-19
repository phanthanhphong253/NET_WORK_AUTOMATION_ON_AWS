"""
AWS Resource Telemetry Collector for AIOps Engine.
Zero-dependency implementation using Python standard library and boto3.
"""

import logging
from typing import Any, Dict, List, Optional
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class AWSResourceCollector:
    """Collects security and network configuration metadata from AWS APIs."""

    def __init__(self, ec2_client: Optional[Any] = None) -> None:
        self.ec2 = ec2_client or boto3.client("ec2")

    def get_security_groups(self, vpc_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieves Security Groups for a specific VPC or all Security Groups in the region.
        """
        filters = []
        if vpc_id:
            filters.append({"Name": "vpc-id", "Values": [vpc_id]})

        try:
            logger.info("Querying EC2 Security Groups with filters: %s", filters)
            paginator = self.ec2.get_paginator("describe_security_groups")
            results: List[Dict[str, Any]] = []

            for page in paginator.paginate(Filters=filters):
                results.extend(page.get("SecurityGroups", []))

            logger.info("Successfully collected %d Security Groups", len(results))
            return results
        except ClientError as err:
            logger.error("Failed to describe security groups: %s", err)
            raise

    def get_route_tables(self, vpc_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieves VPC Route Tables for topology and route path verification.
        """
        filters = []
        if vpc_id:
            filters.append({"Name": "vpc-id", "Values": [vpc_id]})

        try:
            logger.info("Querying EC2 Route Tables with filters: %s", filters)
            response = self.ec2.describe_route_tables(Filters=filters)
            route_tables = response.get("RouteTables", [])
            logger.info("Successfully collected %d Route Tables", len(route_tables))
            return route_tables
        except ClientError as err:
            logger.error("Failed to describe route tables: %s", err)
            raise
