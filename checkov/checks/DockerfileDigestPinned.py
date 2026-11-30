from __future__ import annotations

import re

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.dockerfile.base_dockerfile_check import BaseDockerfileCheck

FROM_PATTERN = re.compile(r"^(?:--platform=\S+\s+)?(\S+)(?:\s+as\s+(\S+))?", re.IGNORECASE)


class DockerfileDigestPinned(BaseDockerfileCheck):
    def __init__(self) -> None:
        super().__init__(
            name="Ensure every base image is pinned by digest (@sha256)",
            id="CKV_DOCKERSEC_1",
            categories=(CheckCategories.SUPPLY_CHAIN,),
            supported_instructions=("FROM",),
        )

    def scan_resource_conf(self, conf):
        stages: set[str] = set()
        for instruction in conf:
            match = FROM_PATTERN.match(instruction["value"].strip())
            if not match:
                return CheckResult.FAILED, [instruction]
            image, alias = match[1], match[2]
            if image not in stages and image != "scratch" and "@sha256:" not in image:
                return CheckResult.FAILED, [instruction]
            if alias:
                stages.add(alias)
        return CheckResult.PASSED, conf


check = DockerfileDigestPinned()
