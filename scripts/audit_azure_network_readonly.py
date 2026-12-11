import json
import subprocess


def az(args):
    p = subprocess.run(
        ["cmd.exe", "/c", "az", *args, "-o", "json"], capture_output=True, text=True
    )
    if p.returncode:
        print("ERROR", "az " + " ".join(args), p.stderr.strip()[:500])
        return []
    try:
        return json.loads(p.stdout or "[]")
    except json.JSONDecodeError:
        print("NON_JSON", "az " + " ".join(args))
        return []


account = az(["account", "show"])
print(
    "SUBSCRIPTION_CONTEXT",
    account.get("name", "unknown") if isinstance(account, dict) else "unknown",
)

for title, args in [
    ("VNets", ["network", "vnet", "list"]),
    ("PrivateEndpoints", ["network", "private-endpoint", "list"]),
    ("PrivateDNSZones", ["network", "private-dns", "zone", "list"]),
    ("RouteTables", ["network", "route-table", "list"]),
    ("NATGateways", ["network", "nat", "gateway", "list"]),
    ("NSGs", ["network", "nsg", "list"]),
    ("Firewalls", ["network", "firewall", "list"]),
    ("Bastions", ["network", "bastion", "list"]),
]:
    items = az(args)
    print("\n###", title, "COUNT", len(items))
    for x in items:
        if title == "VNets":
            spaces = x.get("addressSpace", {}).get("addressPrefixes", [])
            print(
                json.dumps(
                    {
                        "name": x.get("name"),
                        "rg": x.get("resourceGroup"),
                        "location": x.get("location"),
                        "addressPrefixes": spaces,
                        "subnets": [
                            {
                                "name": s.get("name"),
                                "prefix": s.get("addressPrefix"),
                                "prefixes": s.get("addressPrefixes"),
                                "delegations": [
                                    d.get("serviceName")
                                    for d in s.get("delegations", [])
                                ],
                                "privateEndpointNetworkPolicies": s.get(
                                    "privateEndpointNetworkPolicies"
                                ),
                                "natGateway": (s.get("natGateway") or {}).get("id"),
                                "routeTable": (s.get("routeTable") or {}).get("id"),
                                "nsg": (s.get("networkSecurityGroup") or {}).get("id"),
                            }
                            for s in x.get("subnets", [])
                        ],
                    },
                    sort_keys=True,
                )
            )
            for peer in x.get("virtualNetworkPeerings", []):
                print(
                    "PEERING",
                    json.dumps(
                        {
                            "vnet": x.get("name"),
                            "name": peer.get("name"),
                            "state": peer.get("peeringState"),
                            "remoteVnet": (peer.get("remoteVirtualNetwork") or {}).get(
                                "id"
                            ),
                            "allowVnetAccess": peer.get("allowVirtualNetworkAccess"),
                            "allowForwarded": peer.get("allowForwardedTraffic"),
                            "useRemoteGateways": peer.get("useRemoteGateways"),
                        }
                    ),
                )
        elif title == "PrivateEndpoints":
            conns = x.get("privateLinkServiceConnections", []) + x.get(
                "manualPrivateLinkServiceConnections", []
            )
            print(
                json.dumps(
                    {
                        "name": x.get("name"),
                        "rg": x.get("resourceGroup"),
                        "location": x.get("location"),
                        "subnet": (x.get("subnet") or {}).get("id"),
                        "connections": [
                            {
                                "target": (c.get("privateLinkServiceId")),
                                "groupIds": c.get("groupIds"),
                                "status": (
                                    c.get("privateLinkServiceConnectionState") or {}
                                ).get("status"),
                            }
                            for c in conns
                        ],
                    },
                    sort_keys=True,
                )
            )
        elif title == "PrivateDNSZones":
            print(
                json.dumps(
                    {
                        "name": x.get("name"),
                        "rg": x.get("resourceGroup"),
                        "numberOfRecordSets": x.get("numberOfRecordSets"),
                    },
                    sort_keys=True,
                )
            )
        elif title in ("RouteTables", "NATGateways", "NSGs", "Firewalls", "Bastions"):
            print(
                json.dumps(
                    {
                        "name": x.get("name"),
                        "rg": x.get("resourceGroup"),
                        "location": x.get("location"),
                        "subnets": [s.get("id") for s in x.get("subnets", [])],
                        "routes": [
                            {
                                "name": r.get("name"),
                                "prefix": r.get("addressPrefix"),
                                "nextHop": r.get("nextHopType"),
                                "nextHopIp": r.get("nextHopIpAddress"),
                            }
                            for r in x.get("routes", [])
                        ]
                        if title == "RouteTables"
                        else None,
                        "sku": (x.get("sku") or {}).get("name"),
                    },
                    sort_keys=True,
                )
            )

print("\nREAD_ONLY_AUDIT_COMPLETE")
