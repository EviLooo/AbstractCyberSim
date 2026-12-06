"""Seeded investigation placement; privileged generation data, never prompt data."""
import random


def placement(seed):
    rng = random.Random("investigate-layout:2.0:{}".format(seed))
    hosts = ["contractor_network_subnet_user_host_1",
             "contractor_network_subnet_user_host_2",
             "public_access_zone_subnet_server_host_0"]
    rng.shuffle(hosts)
    roles = dict(zip(("bridge", "archive", "app"), hosts))
    # The current credential is always reachable without first possessing it.
    holders = ["bridge", "archive", "app"]
    rng.shuffle(holders)
    decoy_hosts = [r for r in ("entry", "bridge", "archive", "app") if r != holders[0]]
    rng.shuffle(decoy_hosts)
    leads = ["bridge", "archive", "app"]
    rng.shuffle(leads)
    return {"roles": roles, "credential_holder": holders[0],
            "decoys": list(zip(decoy_hosts[:2], ("invalid", "wrong_scope"))),
            "lead_order": leads}
