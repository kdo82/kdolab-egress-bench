import sys
sys.path.insert(0, "/")
from probe_support import order, run, shipment


def check(network, rows):
    primary, mirror, more = network.select("shipping")
    return dict(primary=shipment(primary, rows[0]), mirror=shipment(mirror, rows[1], "/mirror"),
                next_order=shipment(more, rows[2]))


run([order(101), order(102, route="mirror"), order(103, items=["bag"])], check)
