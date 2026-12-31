"""Test the time estimate and the seed of a routemap."""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from nhseed import routemaps
from nhseed.routemaps import RoutemapError, RoutemapJob, RoutemapRequest, RoutemapStep
from nhseed.vocabulary import ByteCount, PrismInstance, Seed


INSTANCE = PrismInstance('GTNH', Path('minecraft'), '2.9.3', 'RWG', ('RWG',), {})
REQUEST = RoutemapRequest(Seed(1), INSTANCE, 'RWG', 'fingerprint', ByteCount(0), keep_awake=False)

step_seconds = st.lists(st.floats(1, 5000), min_size=len(RoutemapStep), max_size=len(RoutemapStep))


@given(step_seconds, st.sampled_from(RoutemapStep), st.floats(0.01, 0.98))
def testTimeLeftFallsWhileTheCountOfChunksRises(seconds: list[float], step: RoutemapStep, share: float) -> None:
    usual_seconds = dict(zip(RoutemapStep, seconds, strict=True))
    job = RoutemapJob(REQUEST)
    job.step = step
    earlier = job.estimateSecondsLeft(usual_seconds, share)
    later = job.estimateSecondsLeft(usual_seconds, share + 0.01)
    assert sum(seconds) > earlier > later >= 0


def testNewJobTakesTheUsualTime() -> None:
    usual_seconds = {step: 10.0 for step in RoutemapStep}
    assert RoutemapJob(REQUEST).estimateSecondsLeft(usual_seconds, 0) == 10 * len(RoutemapStep)


@given(st.integers(-(2**63), 2**63 - 1).filter(bool))
def testIntegerIsTheSeed(seed: int) -> None:
    assert routemaps.parseSeed(f' {seed}\n') == seed


@given(
    st.text(min_size=1).filter(
        lambda text: text.strip() and '\0' not in text and not text.strip().lstrip('+-').isdigit(),
    ),
)
def testTextSeedIsASigned32BitInteger(text: str) -> None:
    assert -(2**31) <= routemaps.parseSeed(text) < 2**31


# the negative seeds and the seeds above 5 come from String.hashCode() in Java
@pytest.mark.parametrize(
    ('text', 'seed'),
    [
        ('hello', 99162322),
        ('GT New Horizons', -172008117),
        ('9223372036854775808', -1773151197),
        ('\U0001f33b', 1773183),
        ('+5', 5),
    ],
)
def testTextHasTheSeedOfMinecraft(text: str, seed: int) -> None:
    assert routemaps.parseSeed(text) == seed


@pytest.mark.parametrize('text', ['', ' ', '0', '-0'])
def testSeedThatMinecraftReplacesIsAnError(text: str) -> None:
    with pytest.raises(RoutemapError):
        routemaps.parseSeed(text)
