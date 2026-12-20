# Custom wedding workspaces

Custom workspaces use UUIDs. The fixture board and participant endpoints retain their existing payloads.

| Method and route | Access | Result |
| --- | --- | --- |
| POST /v1/weddings/{id}/imports | Cognito coordinator | Validates and stores a custom wedding. Send {kind: "custom-workspace", wedding, revision}. Use revision 0 to create. |
| GET /v1/weddings/{id}/board | Owning coordinator | Returns {wedding, revision}. |
| POST /v1/weddings/{id}/workspace-links | Owning coordinator | Send {role, actor} with Driver/cab ID or Guest/family ID. Returns an opaque token valid for one hour. |
| POST /v1/workspace-links/exchange | Role link holder | Send {token}. Returns an allowlisted itinerary for that cab or family. |

The wedding records venue and pickup hubs, one-way travel estimates in minutes, fleet, families and coordinator desks. Date-time inputs are minute-precision India Standard Time. A successful save increments the revision. A stale revision returns HTTP 409 and requires the coordinator to load the current board. Invalid input returns HTTP 422. The server does not return a custom board to another coordinator.

The itinerary is derived from the saved inputs. It is a pickup plan with estimated timings. Existing dispatch events and scoped driver/guest mutations continue to operate on Wedding 101 and use their original contract.
