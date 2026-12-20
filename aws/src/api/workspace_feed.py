"""One upstream attempt per explicit workspace lookup."""
from operations import ArrivalQuery, Mode, RetryPolicy, UrllibHttpClient, fetch_train, fetch_flight

def lookup(mode, number, date, hub, key):
    train = mode == "Train"
    result = {"message": "Provider credentials are unavailable."}
    if key:
        query = ArrivalQuery(wedding_id="workspace", arrival_id="lookup", mode=Mode.TRAIN if train else Mode.FLIGHT,
                             service_number=number, service_date=date, destination=hub)
        options = {} if train else {"free_tier_mode": True, "limit": 1}
        response = (fetch_train if train else fetch_flight)(query, client=UrllibHttpClient(), api_key=key, retry_policy=RetryPolicy(max_attempts=1), **options)
        obs = response.observation
        if obs and not obs.is_mock and (obs.service_number.upper(), obs.service_date, obs.destination.upper()) == (number, date, hub):
            result = {"message": obs.status.value.replace("_", " ").title(), "checked": obs.received_at.isoformat()}
        else:
            result = {"message": "No matching provider observation. Scheduled time retained."}
    return result
