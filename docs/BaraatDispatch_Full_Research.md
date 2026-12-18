# BaraatDispatch — Fog-Resilient Wedding Logistics

**Tagline — When the trains run late, the wedding shouldn't.**

Ashmeet, after researching the official Winter Hacks event, its judging criteria, previous winning projects, existing Indian wedding logistics platforms and AWS capabilities, I would **keep BaraatDispatch and significantly refine its core engineering problem.**

Your idea has the potential to demonstrate competitive programming, backend engineering, distributed systems, database consistency and product design in a single project. It also has a genuinely relatable Indian winter use case.

However, there are some important changes I would make before you start building.

---

# 1. What the judges actually want

I checked the official [Winter Hacks website](https://www.wemakedevs.org/aws/winter) and [competition rulebook](https://www.wemakedevs.org/aws/rules).

The five official judging criteria are as follows. ([wemakedevs.org](https://www.wemakedevs.org/aws/winter?utm_source=chatgpt.com))

| Judging criterion | What BaraatDispatch should demonstrate |
|---|---|
| Idea and impact | A recognizable winter problem affecting real families |
| Built on AWS | AWS services solving meaningful engineering problems |
| Design and usability | An interface a stressed wedding coordinator can immediately understand |
| Execution | A working system that handles unexpected situations |
| Demo video | A memorable, understandable demonstration in under three minutes |

**The most important research finding is that there is no live judging round.** The judges evaluate your recorded submission. Features that exist only in your documentation will have limited value if the video fails to demonstrate them. ([wemakedevs.org](https://www.wemakedevs.org/aws/rules?utm_source=chatgpt.com))

This changes how we should design the entire project.

Every major engineering feature should have a **visually demonstrable consequence**.

## What previous winners tell us

The organizers themselves highlight these previous projects.

| Previous project | Core concept |
|---|---|
| Suraksha | Agentic companion for ageing parents |
| Beacon Night Shift | Voice-based incident response for overnight engineers |
| The Vayu Project | Air-related environmental solution |
| WristHeat | Individual heat-strain monitoring |

These are featured on the official Winter Hacks page. ([wemakedevs.org](https://www.wemakedevs.org/aws/winter?utm_source=chatgpt.com))

My interpretation is that strong submissions combine a specific human problem, a clear technical challenge and an immediately understandable experience.

There is no published evidence that judges prefer deterministic systems over AI. Your observation about the six prompts is valuable, but I would treat it as a design insight rather than an official scoring rule.

---

# 2. Research findings that improve your idea

## Finding 1 — The winter problem is substantial

According to an official Ministry of Civil Aviation response in Parliament dated March 19, 2026, fog affected Delhi's IGI Airport between December 10, 2025 and February 10, 2026.

- **589 flights were cancelled.**
- **538 flights were delayed.**

That represents 1,127 disrupted flights at a single airport during that period. ([sansad.in](https://sansad.in/getFile/loksabhaquestions/annex/187/AU4482_Qw1vG3.pdf?source=pqals&utm_source=chatgpt.com#page=1))

You can use this evidence in your project introduction and README.

> During the previous winter, fog disrupted over 1,100 flights at Delhi Airport alone. Every delayed arrival can disrupt an entire wedding's carefully planned transportation schedule.

This gives your project a credible starting point without inventing market statistics.

## Finding 2 — Wedding transportation software already exists

This is particularly important for originality.

I found several existing products operating in this space.

| Platform | Existing capabilities |
|---|---|
| [Weddingkart](https://www.weddingkart.co/features/ai-travel-assistant) | AI ticket extraction, arrival grouping, driver assignment and WhatsApp rosters |
| [Unio](https://www.unio.events/) | Wedding transport scheduling and driver conflict detection |
| [Cabto](https://www.cabto.in/) | Wedding logistics, guest communication and GPS tracking |
| [DigiEvents](https://digiflyer.in/) | Wedding management, ticket parsing and logistics |

These capabilities are advertised on their respective product pages. ([weddingkart.co](https://www.weddingkart.co/features/ai-travel-assistant?utm_source=chatgpt.com), [unio.events](https://www.unio.events/?utm_source=chatgpt.com), [cabto.in](https://www.cabto.in/?utm_source=chatgpt.com), [digiflyer.in](https://digiflyer.in/?utm_source=chatgpt.com))

Consequently, building another wedding dashboard with cab assignments, ticket scanning and WhatsApp notifications would give you relatively weak differentiation.

The opportunity I found is **automatic, explainable recovery from transportation disruptions while preserving existing commitments**.

The public product descriptions I reviewed did not establish that they provide this complete combination of capabilities. That is a defensible differentiation claim, although it does not prove that no competitor has implemented it.

---

# 3. Final refined project definition

# BaraatDispatch

### An event-driven, disruption-aware transportation coordination system for Indian winter weddings.

BaraatDispatch helps wedding coordinators manage guest pickups across railway stations, airports and hotels using a limited fleet of hired vehicles.

When winter fog delays trains or flights, a vehicle becomes unavailable, guests arrive unexpectedly, or drivers begin previously assigned journeys, BaraatDispatch recalculates the affected portion of the transportation plan.

It considers vehicle capacity, luggage requirements, guest accessibility needs, arrival uncertainty, waiting-time limits and existing driver commitments.

The system preserves unaffected assignments, protects active journeys, explains why each reassignment was necessary and communicates revised instructions only to the people affected.

### One-line elevator pitch

> BaraatDispatch automatically repairs wedding transportation schedules when winter fog disrupts arrivals, keeping families together, protecting vulnerable guests and preventing conflicting driver assignments.

### The central engineering challenge

**How do you continuously repair a transportation schedule under uncertain arrivals, limited resources and concurrent real-world actions while causing the smallest possible disruption?**

That is the problem your entire project should revolve around.

---

# 4. How BaraatDispatch combines all six Winter Hacks patterns

| Official prompt | Underlying engineering concept | BaraatDispatch implementation |
|---|---|---|
| Fog Mode | Uncertain arrival information | Arrival uncertainty and delay hysteresis |
| Shaadi Seating Solver | Constraint satisfaction | Capacity-aware guest pooling |
| Clear Air Window | Data freshness | Timestamped arrival reliability |
| Andaaz Se | Unstructured information extraction | Optional ticket information extraction |
| Blanket Run | Concurrent state reconciliation | Driver commitment protection |
| Secret Santa | Minimal assignment repair | Reassign only affected guest groups |

This is where your idea becomes particularly strong. You have a natural reason to implement several of the engineering challenges represented in the official prompts.

You should still present it as one coherent product with one primary purpose.

---

# 5. The five features that should define the project

## Feature 1 — Disruption-aware dispatch engine

**Priority — P0 | Essential**

This is your core algorithm.

The coordinator enters or imports the following information.

### Guest information

- Family name
- Number of passengers
- Arrival station or airport
- Scheduled arrival
- Updated arrival time
- Luggage count
- Accessibility requirements
- Maximum acceptable waiting time
- Destination
- Family grouping

### Vehicle information

- Driver
- Passenger capacity
- Luggage capacity
- Current location
- Available time
- Existing assignments
- Vehicle accessibility
- Current journey status

The engine produces a feasible pickup schedule and revises it whenever an important event occurs.

### Example

A wedding has four vehicles and sixteen guests.

| Vehicle | Original assignment | Pickup time |
|---|---|---|
| Cab 01 | Sharma grandparents and Mehta family | 5:15 AM |
| Cab 02 | Kapoor family | 6:05 AM |
| Cab 03 | Gill family | 6:15 AM |
| Cab 04 | Airport pickup | 6:30 AM |

The Mehta family's train is delayed by 45 minutes.

A basic system would show a delay notification and leave the coordinator to solve the resulting problems.

BaraatDispatch evaluates the available alternatives.

| Possible action | Decision |
|---|---|
| Hold Cab 01 until the Mehtas arrive | Rejected due to grandparents' waiting limit |
| Move the Mehtas to Cab 02 | Feasible if capacity remains available |
| Move the Mehtas to Cab 03 | Feasible, with a longer wait |
| Change the airport pickup | Unnecessary |
| Hire another vehicle | Unnecessary |

The engine selects Cab 02.

The coordinator immediately sees the result.

> **Pickup plan repaired**
>
> Mehta family moved from Cab 01 to Cab 02.  
> Sharma grandparents retain their original pickup.  
> Three other family assignments remain unchanged.  
> Additional vehicles required — 0.

This is the type of interaction that makes the engineering understandable.

---

## Feature 2 — Warm Wait

**Priority — P0 | Primary product differentiator**

This is the feature I would add to make the project specifically valuable during winter.

There is a meaningful difference between a train arriving and a passenger being ready for pickup.

A passenger might still be collecting luggage, walking across platforms or waiting inside a terminal.

BaraatDispatch distinguishes between these states.

- Expected arrival
- Arrived at station
- Waiting indoors
- Ready for pickup
- Vehicle at meeting point
- Guest picked up

Instead of immediately telling guests to come outside, the system coordinates the last part of the pickup.

### Guest experience

> **Good morning, Mrs. Sharma**
>
> Your vehicle is approximately 14 minutes away.
>
> Please remain inside the waiting area for now.
>
> We will update you when your driver reaches the pickup point.

When the driver confirms arrival at the designated meeting point, the guest receives updated instructions.

> **Your vehicle has arrived**
>
> Pickup point — Gate 2  
> Vehicle — White Innova  
> Registration — DL XX XXXX  
> Driver — Rajesh  
>
> [View pickup details] [Call coordinator]

### Why this matters

Most transportation systems optimize vehicle utilization and travel time.

BaraatDispatch also minimizes unnecessary outdoor waiting during winter.

That gives you a distinct human-centered optimization objective.

### Configurable protection rules

| Guest category | Example maximum planned wait after readiness |
|---|---:|
| Elderly guests | 20 minutes |
| Guests requiring assistance | 15 minutes |
| Families with infants | 20 minutes |
| Other guests | 40 minutes |

These should be configurable coordinator preferences, not universal medical or safety recommendations.

The system should report a violation when meeting a limit becomes impossible.

**This is the feature I would use as the emotional center of the entire demo.**

---

## Feature 3 — Minimal-disruption replanning

**Priority — P0 | Algorithmic differentiator**

Imagine that you have eight vehicles, fifty guests and a completely functional transportation schedule.

One train experiences a fifteen-minute delay.

A naive optimization algorithm might generate a mathematically efficient new schedule that changes five drivers and twelve families.

That creates additional coordination problems.

Your algorithm should preserve existing commitments whenever possible.

### Introduce three levels of assignment commitment

| Assignment state | Behavior |
|---|---|
| Flexible | Can be changed automatically |
| Confirmed | Can change with a substantial penalty and a clear notification |
| Locked | Cannot be automatically reassigned |

Locked assignments include journeys where the driver has started travelling toward the pickup or guests are already onboard.

### Example

| Metric | Original plan | Global rescheduling | Minimal repair |
|---|---:|---:|---:|
| Families reassigned | 0 | 6 | 1 |
| Drivers affected | 0 | 5 | 2 |
| Revised guest instructions | 0 | 6 | 1 |
| Estimated fleet travel | 120 km | 103 km | 107 km |

These are illustrative values for a potential demonstration, not measured performance.

The important engineering decision is that a slightly shorter journey may be undesirable if it causes widespread operational disruption.

---

## Feature 4 — Concurrent driver commitment protection

**Priority — P0 | Distributed systems differentiator**

This is the feature that can demonstrate your backend engineering ability particularly well.

Consider the following race condition.

1. Cab 02 is available for reassignment.
2. The dispatch engine reads Cab 02 at version 14.
3. The driver confirms departure using their mobile interface.
4. Cab 02 changes to `EN_ROUTE`, version 15.
5. The dispatch engine attempts to commit its previously calculated schedule using version 14.

DynamoDB rejects the stale transaction.

The system reloads the current state, excludes the locked journey and calculates another feasible assignment.

### Driver state machine

```mermaid
stateDiagram-v2
    [*] --> AVAILABLE
    AVAILABLE --> ASSIGNED
    ASSIGNED --> CONFIRMED
    CONFIRMED --> EN_ROUTE
    EN_ROUTE --> ARRIVED
    ARRIVED --> PICKED_UP
    PICKED_UP --> COMPLETED
    COMPLETED --> AVAILABLE
    ASSIGNED --> AVAILABLE: Released
    CONFIRMED --> AVAILABLE: Authorized cancellation
    AVAILABLE --> UNAVAILABLE
    UNAVAILABLE --> AVAILABLE
```

### Important technical correction

Your original proposal mentions `ConditionalCheckFailedException`.

For a standalone conditional update, that can be the appropriate exception. For a DynamoDB `TransactWriteItems` operation, the failed conditions generally result in `TransactionCanceledException`, with a cancellation reason such as `ConditionalCheckFailed`.

DynamoDB transactions support atomic changes across multiple items, meaning that the entire transaction succeeds or fails together. ([docs.aws.amazon.com](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html?utm_source=chatgpt.com), [docs.aws.amazon.com](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html?utm_source=chatgpt.com))

### Example conditional expression

```python
ConditionExpression = (
    "#version = :expected_version AND "
    "#status IN (:assigned, :confirmed)"
)
```

You should conditionally update all the relevant vehicle schedules and guest assignments together.

Checking only the vehicle's current status is insufficient because a vehicle could still receive overlapping future assignments.

### What judges should see

> **Concurrent update detected**
>
> Cab 02 has already departed.  
> Outdated assignment rejected.  
> Existing journey protected.  
> Mehta family reassigned to Cab 03.

The important outcome is that the driver never receives two contradictory valid assignments.

---

## Feature 5 — Explainable dispatch decisions

**Priority — P0 | Trust and usability differentiator**

Every automatic decision should have a human-readable explanation.

When a coordinator selects a changed assignment, open a decision panel.

### Why was this family reassigned?

> **Mehta Family**
>
> Original vehicle — Cab 01  
> Updated vehicle — Cab 02
>
> **Reason**
>
> Train delayed by 45 minutes.
>
> Holding Cab 01 would exceed the grandparents' configured waiting limit.
>
> **Alternatives evaluated**
>
> - Cab 01 rejected due to waiting-time violation.
> - Cab 02 selected with sufficient seats and luggage space.
> - Cab 03 available with an additional ten-minute wait.
> - Cab 04 excluded because it is assigned to a different airport pickup.

Generate these explanations directly from the constraint solver's decisions.

You do not need an LLM to produce them.

This makes your algorithm transparent, debuggable and much easier to demonstrate.

---

# 6. The most important technical component — The optimization engine

Your project is a variation of the **Dynamic Vehicle Routing Problem with Time Windows (DVRPTW)**, combined with capacitated assignment and schedule repair.

Google's OR-Tools documentation covers vehicle routing with time windows, travel-time matrices and feasible arrival schedules. These provide a strong foundation for your implementation. ([developers.google.com](https://developers.google.com/optimization/routing/vrptw?utm_source=chatgpt.com))

## Recommended algorithm

I recommend a two-stage architecture.

### Stage 1 — Generate feasible assignments

For each guest group, determine which existing or additional vehicle runs are feasible.

A candidate must satisfy the following constraints.

- Sufficient passenger capacity.
- Sufficient luggage capacity.
- Compatible pickup location.
- Suitable accessibility.
- Feasible travel time.
- No overlapping vehicle journeys.
- No automatic modification of active journeys.
- Maximum configured waiting time.
- Families remain together.

For example, suppose you have the following groups.

| Family | Members | Bags | Ready time | Maximum wait |
|---|---:|---:|---|---:|
| Sharma | 2 | 1 | 5:05 AM | 20 min |
| Mehta | 2 | 2 | 5:55 AM | 30 min |
| Kapoor | 4 | 3 | 6:00 AM | 30 min |
| Gill | 2 | 2 | 6:10 AM | 30 min |

Available vehicle runs at the same pickup point are as follows.

| Vehicle | Seats | Bags | Pickup |
|---|---:|---:|---|
| Cab 01 | 4 | 4 | 5:15 AM |
| Cab 02 | 7 | 5 | 6:05 AM |
| Cab 03 | 4 | 4 | 6:15 AM |

I checked all 81 possible family-to-vehicle combinations for this small example.

Exactly two complete assignments satisfy the stated constraints.

- Mehta family can share Cab 02 with the Kapoor family.
- Mehta family can share Cab 03 with the Gill family.

If Cab 02's existing passenger list becomes locked, only the second arrangement remains feasible.

This gives you a small, reproducible test case for the project.

### Stage 2 — Select the least disruptive solution

Use **Google OR-Tools CP-SAT** with Python for the bounded assignment problem.

Define a binary decision variable.

$$
x_{g,r} =
\begin{cases}
1 & \text{if group }g\text{ is assigned to run }r\\
0 & \text{otherwise}
\end{cases}
$$

Include an unassigned variable to represent cases requiring coordinator intervention.

$$\sum_r x_{g,r}+u_g=1$$

Capacity constraints become

$$\sum_g passengers_g \cdot x_{g,r}\leq seats_r$$

$$\sum_g luggage_g \cdot x_{g,r}\leq luggageCapacity_r$$

For each feasible assignment, calculate waiting time.

$$W_{g,r}=pickupTime_r-readyTime_g$$

A candidate is eligible only if

$$0\leq W_{g,r}\leq maxWait_g$$

Active journeys retain their existing assignments.

### Optimization priorities

Use a hierarchical objective.

| Priority | Objective |
|---|---|
| 1 | Minimize unserved priority guest groups |
| 2 | Minimize all unserved guest groups |
| 3 | Minimize changes to confirmed assignments |
| 4 | Minimize priority guest waiting |
| 5 | Minimize total guest waiting |
| 6 | Minimize additional vehicle usage and travel |

Use sequential optimization with previous objective values fixed, or carefully bounded integer weights.

This prevents a small reduction in driving distance from outweighing an important guest commitment.

### Why I recommend CP-SAT

- Handles discrete constraints effectively.
- Supports family grouping.
- Supports conditional assignments.
- Allows custom disruption penalties.
- Makes the solution explainable.
- Fits your Python and competitive programming background.

For the hackathon, operate on a bounded set of candidate pickup runs. Full citywide dynamic route optimization can remain a future extension.

---

# 7. Fog intelligence engine

You should avoid treating every arrival update as equally reliable.

## A. Arrival uncertainty

Suppose a train is scheduled to arrive at 5:00 AM.

The last reported delay is 30 minutes.

If the update is fresh, the system has relatively recent information. If the same update is an hour old, the coordinator should see greater uncertainty.

Display something like this.

| Arrival | Last update | Estimated arrival window | Reliability |
|---|---|---|---|
| Rajdhani | 2 min ago | 5:25–5:35 AM | High |
| Shatabdi | 18 min ago | 6:05–6:35 AM | Medium |
| Express | 55 min ago | 7:10–8:10 AM | Low |

The intervals above are illustrative heuristic ranges. They should not be presented as calibrated statistical predictions.

A simple initial model could be

$$U = U_{base}+\alpha A+\beta F$$

Where

- $U$ represents arrival uncertainty in minutes.
- $A$ represents the age of the last update.
- $F$ represents normalized fog severity.
- $\alpha,\beta$ are configurable parameters.

Display the arrival window as

$$[ETA-U,\ ETA+U]$$

Separate this from the guest's actual confirmed readiness.

## B. Hysteresis and schedule stability

Consider consecutive train delay updates.

```text
10 min → 12 min → 9 min → 14 min → 11 min
```

Your application should avoid recalculating and communicating a new schedule after every small fluctuation.

Suggested starting configuration:

| Condition | Action |
|---|---|
| Update remains within available schedule slack | Update ETA only |
| Projected waiting limit is approaching | Mark assignment at risk |
| Confirmed delay breaks a constraint | Trigger immediate repair |
| Minor uncertain threshold crossing | Require another update before replanning |
| Driver starts journey | Lock the journey immediately |
| Feed becomes stale | Widen uncertainty and request confirmation |
| Older event arrives after a newer update | Ignore the outdated event |

You can also enforce a short cooldown for non-critical replans.

Critical constraint violations should bypass that cooldown.

---

# 8. Recommended AWS architecture

I would simplify your original AWS stack while making its database and event-handling behavior stronger.

```mermaid
flowchart TD
    A["Coordinator dashboard"] --> D["API Gateway"]
    B["Driver mobile card"] --> D
    C["Guest pickup link"] --> D

    D --> E["Lambda API handlers"]
    E --> F["DynamoDB"]

    G["Fog simulator or arrival feed"] --> H["EventBridge"]
    H --> I["Dispatch workflow"]

    I --> J["Load current schedule"]
    J --> K["Python optimization Lambda"]
    K --> L["Validate proposed assignments"]
    L --> M["DynamoDB transaction"]

    M -->|Conflict| J
    M -->|Committed| F

    F --> N["DynamoDB Streams"]
    N --> O["Notification Lambda"]
    O --> P["Guest and driver updates"]

    Q["CloudWatch"] --> I
```

## Final recommended technology stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React + TypeScript + Vite | Fast, maintainable frontend |
| Styling | Tailwind CSS + shadcn/ui | Consistent interface |
| Animation | Motion | Visualize assignment changes |
| Client state | TanStack Query | Server synchronization |
| Backend | Python + AWS Lambda | APIs and business logic |
| Optimization | Google OR-Tools CP-SAT | Constraint solving |
| API | Amazon API Gateway | REST endpoints |
| Database | Amazon DynamoDB | Authoritative dispatch state |
| Event routing | Amazon EventBridge | Arrival and disruption events |
| Workflow | AWS Step Functions | Replanning orchestration if time permits |
| Change processing | DynamoDB Streams | Post-commit processing |
| Authentication | Amazon Cognito | Coordinator authentication |
| Hosting | AWS Amplify Hosting | Public application |
| Monitoring | Amazon CloudWatch | Logs and performance measurements |
| Infrastructure | AWS SAM | Reproducible deployment |
| Testing | Pytest + Playwright | Algorithm, API and interface tests |

### Architecture decisions I would make

**Use Python for the optimizer.** Your ML and Python experience will help you implement and test the constraints quickly.

**Use a Lambda container image for OR-Tools if dependency packaging becomes difficult.** Build it for the same architecture and runtime environment as your Lambda deployment.

**Use short polling initially.** Refresh active coordinator and driver screens every two to five seconds. Add WebSockets only if the core workflow is already reliable.

**Keep Step Functions optional.** A Lambda orchestration function is sufficient for the first working version.

**Skip Cedar initially.** The authorization and operational constraints can be implemented directly in your backend.

**Avoid mandatory SMS integration.** AWS's domestic Indian SMS routes involve sender registration and DLT-related requirements. International routes have different conditions. A working in-app notification experience is a safer dependency for a short hackathon. ([docs.aws.amazon.com](https://docs.aws.amazon.com/sms-voice/latest/userguide/registrations-sms-senderid-india.html?utm_source=chatgpt.com), [docs.aws.amazon.com](https://docs.aws.amazon.com/sms-voice/latest/userguide/registrations-sms-senderid-india-routes.html?utm_source=chatgpt.com))

Also, avoid promising zero AWS cost. Use the available credits, configure a budget alert and monitor actual usage.

---

# 9. Database design

Use a DynamoDB table with wedding-specific partitioning.

### Table — BaraatDispatch

| Partition key | Sort key | Purpose |
|---|---|---|
| `WED#101` | `META` | Wedding configuration |
| `WED#101` | `PLAN` | Current schedule revision |
| `WED#101` | `GUEST#001` | Guest group |
| `WED#101` | `CAB#001` | Vehicle and availability |
| `WED#101` | `RUN#001` | Scheduled journey |
| `WED#101` | `ARRIVAL#001` | Train or flight information |
| `WED#101` | `EVENT#001` | Processed disruption event |
| `WED#101` | `DECISION#001` | Replanning explanation |
| `WED#101` | `OUTBOX#001` | Pending notification |

### Example vehicle record

```json
{
  "PK": "WED#101",
  "SK": "CAB#002",
  "driverId": "DRV002",
  "vehicleType": "Innova",
  "seatCapacity": 7,
  "luggageCapacity": 5,
  "status": "CONFIRMED",
  "currentRunId": "RUN002",
  "availableFrom": "2026-12-19T05:30:00+05:30",
  "location": "NDLS",
  "version": 14
}
```

### Example disruption event

```json
{
  "eventId": "EVT-1042",
  "eventType": "TRAIN_DELAY_UPDATED",
  "weddingId": "101",
  "arrivalId": "TRAIN001",
  "previousDelayMinutes": 5,
  "currentDelayMinutes": 45,
  "source": "SIMULATOR",
  "sequenceNumber": 17,
  "observedAt": "2026-12-19T04:45:00+05:30"
}
```

## Reliability mechanisms

Implement the following four mechanisms.

| Mechanism | Problem solved |
|---|---|
| Optimistic version checks | Prevents stale updates |
| Atomic transactions | Prevents partially committed plans |
| Event idempotency | Prevents duplicate processing |
| Transactional outbox | Prevents notifications for uncommitted changes |

For a small wedding, the simplest reliable approach is to maintain a wedding-level schedule revision.

Every operation that affects dispatch decisions must validate and increment that revision, including the driver's departure action.

The planner reads a consistent schedule, computes its proposed changes and commits them only if the revision is unchanged.

If a conflict occurs, reload and recompute with bounded retries.

DynamoDB transactions support up to 100 actions and an aggregate transaction size of 4 MB. Keep the hackathon repair scope within these limits. ([docs.aws.amazon.com](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html?utm_source=chatgpt.com))

For notifications, use a unique identifier derived from the plan revision, recipient and change type so retries do not generate repeated visible messages.

---

# 10. The feature that could make your demo memorable — Fog Simulator

I would make this a first-class feature of your project.

Give the coordinator a **Simulation Mode** that operates against the actual backend and optimizer using synthetic wedding data.

### Simulator controls

| Control | Simulated event |
|---|---|
| 🌫️ Dense fog | Delay an incoming train by 160 minutes |
| 🚆 Minor delay | Introduce an eight-minute arrival change |
| 🚗 Vehicle breakdown | Make an available cab unavailable |
| 👨‍👩‍👧 Unexpected family | Add a new four-person guest group |
| 📡 Stale telemetry | Stop arrival updates |
| 🧳 Additional luggage | Exceed an assigned vehicle's capacity |
| ⚡ Concurrent dispatch | Race driver departure against replanning |
| 🔁 Duplicate event | Deliver the same delay event twice |

Each button must execute genuine backend logic.

The system should calculate the outcome instead of displaying prewritten results.

### What changes visually

- The affected train turns amber.
- At-risk journeys are highlighted.
- The optimizer evaluates alternatives.
- Changed assignments move to their new vehicles.
- Locked journeys remain visually stationary.
- The decision timeline records the repair.
- The corresponding driver and guest cards update.

Include a reset button so you can repeat demonstrations reliably.

---

# 11. Frontend and product design

I would build three separate experiences.

## A. Coordinator — Dispatch Control

This should be the most polished screen.

### Top summary

| Guests | Vehicles | Active journeys | At risk | Awaiting action |
|---:|---:|---:|---:|---:|
| 64 | 8 | 3 | 2 | 1 |

### Main interface

- Left panel containing upcoming train and flight arrivals.
- Center panel containing vehicle schedules on a horizontal timeline.
- Right panel containing disruptions and recommended actions.
- Bottom panel containing the decision history.

The vehicle timeline should be your primary visual element.

Represent each vehicle as a row with journey blocks positioned according to actual time.

When replanning occurs, animate only the changed blocks.

### Recommended design language

| Element | Recommendation |
|---|---|
| Background | Warm ivory `#F8F6F1` |
| Primary | Midnight blue `#14283F` |
| Secondary | Muted saffron `#D89532` |
| Successful | Emerald `#17866B` |
| Warning | Amber `#E4A11B` |
| Critical | Red `#C94444` |
| Typography | Manrope or Inter |
| Visual identity | Subtle winter fog and Indian wedding motifs |

Keep the interface professional, warm and operational.

Avoid filling the dashboard with unnecessary graphs, decorative gradients and generic AI chatbot components.

## B. Driver — One-action mobile card

The driver should see only the currently relevant information.

> **Next pickup**
>
> Sharma Family · 2 passengers  
> New Delhi Railway Station  
> Gate 2 · 5:15 AM  
> One luggage item  
>
> **[Start journey]**
>
> [Open navigation]  
> [Report issue]

As the journey progresses, the primary button changes.

- Start journey
- Arrived
- Guests picked up
- Complete journey

Use server-confirmed state for all important actions.

If the driver is offline, display the last synchronized information and clearly indicate that a pending action has not yet been confirmed.

## C. Guest — No-install pickup experience

A guest receives a private link with a simplified interface.

- Driver name
- Vehicle details
- Meeting point
- Pickup status
- Last updated time
- Coordinator contact
- English and Hindi language toggle
- Confirm readiness button

The guest link should use an unguessable, expiring token restricted to that guest group's information.

Guests should never have access to the whole wedding roster.

---

# 12. Should you add AI?

Given your AI/ML background, I would include one optional AI-assisted feature if the core system is complete.

## Intelligent ticket ingestion

Allow the wedding coordinator to upload a train or flight ticket.

Extract the following fields.

- Passenger name
- Train or flight number
- Arrival date
- Arrival station
- Scheduled arrival
- Passenger count

Possible implementation:

```mermaid
flowchart TD
    A["Ticket upload"] --> B["Private S3 storage"]
    B --> C["Amazon Textract"]
    C --> D["Structured field extraction"]
    D --> E{"Fields reliable?"}
    E -->|Yes| F["Review extracted details"]
    E -->|No| G["Highlight missing information"]
    G --> F
    F --> H["Coordinator confirms"]
    H --> I["Add guest arrival"]
```

Amazon Bedrock could optionally help structure extracted text, with deterministic field validation and coordinator confirmation.

However, existing products already advertise ticket extraction. It should support your core dispatch functionality rather than become the main selling point.

### AI features I would avoid

- Generic wedding chatbot.
- LLM-generated cab allocations.
- AI-generated driver decisions.
- Training a fog prediction model without suitable historical data.
- Multi-agent systems with no meaningful operational purpose.

Your optimization engine should remain deterministic and testable.

---

# 13. Real-world data strategy

Do not make your project dependent on obtaining a production railway tracking API during the hackathon.

Use a provider-based architecture.

| Provider | Implementation |
|---|---|
| Train arrival provider | Simulator and manual updates |
| Flight arrival provider | Simulator initially |
| Weather provider | Optional external weather API |
| Travel-time provider | Fixed travel-time matrix for the demonstration |
| Guest readiness provider | Guest confirmation |
| Vehicle status provider | Driver mobile interface |

Build an adapter so simulated and real events enter the same processing pipeline.

```python
class ArrivalProvider:

    def get_arrival(self, arrival_id):
        raise NotImplementedError
```

```python
class SimulatedArrivalProvider(ArrivalProvider):
    pass


class LiveArrivalProvider(ArrivalProvider):
    pass
```

Clearly label simulated information in the UI and video.

The solver, database transactions, driver actions and schedule updates should execute for real.

---

# 14. Edge cases you must handle

These are the test scenarios that will make your project technically convincing.

| Scenario | Expected behavior |
|---|---|
| Train delayed by eight minutes | Preserve feasible assignments |
| Train delayed by three hours | Repair affected journeys |
| Two coordinators assign the same vehicle | Only a valid transaction commits |
| Driver departs during replanning | Reject outdated plan and recompute |
| Same delay event delivered twice | Process only once |
| Older telemetry arrives late | Ignore outdated information |
| Guest carries unexpected luggage | Recheck vehicle feasibility |
| Assigned vehicle breaks down | Find a replacement or escalate |
| Elderly guest faces excessive waiting | Prioritize feasible alternatives |
| No vehicle can accommodate the family | Explain the unmet requirement |
| Guest arrives early | Reconsider compatible available runs |
| Driver loses connectivity | Show synchronization state |
| Notification delivery fails | Retry without reverting the schedule |
| Guest opens another family's URL | Deny unauthorized access |

### One particularly important case

The application must handle situations where no feasible solution exists.

For example:

> **Coordinator action required**
>
> Six passengers are ready at New Delhi Railway Station.
>
> The largest available vehicle has four seats.
>
> No valid assignment exists without splitting the family.
>
> Suggested action — Arrange one additional six-seat vehicle or obtain permission to split the group.

An honest infeasibility explanation is more convincing than silently violating your constraints.

---

# 15. Measure your engineering performance

This can distinguish your submission from teams that only demonstrate a visually attractive application.

Build a small benchmark suite comparing two algorithms.

### Baseline algorithm

First available feasible vehicle assignment with greedy pooling.

### Your algorithm

Constraint-aware, minimal-disruption schedule repair.

Run both against identical seeded synthetic scenarios.

| Metric | What it measures |
|---|---|
| Average guest waiting time | Guest convenience |
| Priority guest waiting time | Protection of vulnerable guests |
| Assignment changes | Operational disruption |
| Driver instructions changed | Communication overhead |
| Unserved guest groups | Service coverage |
| Capacity violations | Correctness |
| Double bookings | Transactional consistency |
| Optimization latency | Responsiveness |
| Duplicate notifications | Event reliability |

### Suggested engineering targets

| Metric | Target |
|---|---:|
| Double bookings in concurrency tests | 0 |
| Invalid capacity assignments | 0 |
| Automatic active-journey reassignments | 0 |
| Duplicate visible updates in replay tests | 0 |
| Typical replan time for demo fleet | Under 2 seconds |
| Simulation scenarios | 50–100 |
| Concurrent action tests | 100+ |

These are targets to validate, not results you should claim before testing.

Record the real results and include them in your README.

Given your data science background, you could generate a compact benchmark visualization comparing greedy dispatch with minimal-disruption repair.

---

# 16. Development roadmap for the remaining hackathon

Today is Friday, December 18, 2026. The official submission deadline is Sunday, December 20, at midnight IST. ([wemakedevs.org](https://www.wemakedevs.org/aws/winter?utm_source=chatgpt.com))

You should prioritize ruthlessly.

## Friday, December 18 — Core engineering

- [ ] Create public GitHub repository.
- [ ] Define data models.
- [ ] Prepare synthetic wedding dataset.
- [ ] Implement guest-to-run assignment solver.
- [ ] Implement waiting-time and capacity constraints.
- [ ] Implement minimal-disruption repair.
- [ ] Deploy DynamoDB and Lambda APIs.
- [ ] Test the main delay scenario.

**End-of-day milestone:** A delay event produces a valid revised schedule through the backend.

## Saturday, December 19 — Product integration

- [ ] Complete coordinator dashboard.
- [ ] Build the vehicle timeline.
- [ ] Build driver and guest cards.
- [ ] Implement the fog simulator.
- [ ] Add DynamoDB transactional updates.
- [ ] Implement concurrency conflict recovery.
- [ ] Add decision explanations.
- [ ] Deploy frontend through Amplify.
- [ ] Test end-to-end disruption recovery.

**End-of-day milestone:** The entire demonstration works across two browser windows.

## Sunday, December 20 — Testing and submission

- [ ] Run benchmark scenarios.
- [ ] Validate race conditions.
- [ ] Test inaccessible and stale data.
- [ ] Improve mobile responsiveness.
- [ ] Finalize README and architecture diagram.
- [ ] Record demo video.
- [ ] Upload to YouTube.
- [ ] Check links in a signed-out browser.
- [ ] Submit by approximately 9 PM IST to retain a buffer.

---

# 17. What to build and what to eliminate

| Feature | Priority |
|---|---|
| Constraint-based guest allocation | P0 |
| Automatic delay recovery | P0 |
| Minimal-disruption repair | P0 |
| Driver commitment protection | P0 |
| Warm Wait guest experience | P0 |
| Explainable decisions | P0 |
| Fog simulator | P0 |
| AWS deployment | P0 |
| Benchmark comparison | P1 |
| Hindi guest interface | P1 |
| Step Functions visualization | P1 |
| Real weather integration | P1 |
| Ticket OCR | P2 |
| Live GPS tracking | P2 |
| WhatsApp Business integration | P2 |
| Full road-network routing | P2 |
| Bedrock assistant | P2 |

**Complete every P0 feature before starting P2.**

---

# 18. The three-minute demo strategy

I would target **2 minutes and 50 seconds**.

## 0:00–0:20 — Emotional opening

Start with an Indian wedding photograph or an original illustration, a foggy railway station and a simulated wedding coordination conversation.

Narration:

> It's five in the morning in Delhi. Your sister is getting married today. Sixty relatives are arriving across the city, eight cabs have been booked, and your grandparents are waiting at the railway station. Then one train gets delayed by three hours. Suddenly, every pickup you planned starts falling apart.

## 0:20–0:45 — Introduce the product

Show the working coordinator dashboard.

> Meet BaraatDispatch, a transportation coordination system that automatically repairs wedding pickup schedules when winter fog disrupts travel.

Show the guest groups, vehicles and existing assignments.

## 0:45–1:20 — The first major demonstration

Click **Inject Fog Delay**.

Show the affected vehicle, priority guest and proposed replacement.

The optimizer repairs the schedule.

Display:

- Families reassigned.
- Existing commitments preserved.
- Waiting-time changes.
- Reason for reassignment.

Narration:

> Holding this vehicle would leave the grandparents waiting beyond their configured limit. BaraatDispatch keeps their original pickup and moves the delayed family to another compatible vehicle.

## 1:20–1:50 — The engineering demonstration

Open the driver screen alongside the dispatch board.

Trigger a simultaneous departure and reassignment.

For a reproducible demonstration, pause the planner after it reads the schedule, commit the driver's departure, then resume the planner's conditional write.

Show the actual transaction failure and successful recomputation.

> But what happens if the driver has already left? Our DynamoDB transaction detects that the schedule has changed, rejects the outdated reassignment and computes a new plan around the active journey.

## 1:50–2:10 — The human impact

Show the guest's Warm Wait screen.

> Guests don't need to install an application or follow dozens of WhatsApp messages. They receive a private pickup link and can remain indoors until their vehicle is ready.

## 2:10–2:35 — AWS architecture and evidence

Show:

- A real Lambda invocation.
- A DynamoDB schedule revision.
- An EventBridge event or Step Functions execution.
- A short benchmark comparison using actual measured results.

Keep this section focused.

## 2:35–2:50 — Closing

> Winter fog is unpredictable. Wedding logistics shouldn't have to be. BaraatDispatch keeps families together, protects existing journeys and helps the person managing the wedding enjoy it too.

End with your project name and tagline.

---

# 19. Final submission-ready project description

You can use the following as your project proposal and adapt the implementation claims once the corresponding features are working.

## Project Title

**BaraatDispatch — Fog-Resilient Wedding Transportation Coordination**

## Problem Statement

Indian winters bring together two familiar experiences, wedding celebrations and severe travel disruptions caused by dense fog. At weddings, transportation is often coordinated through spreadsheets, phone calls and WhatsApp conversations. A single delayed train or flight can cause cascading scheduling conflicts, unnecessary vehicle journeys and prolonged waiting for elderly guests and families.

Existing static transportation schedules become difficult to maintain when arrival information changes, vehicles become unavailable or drivers have already started their journeys.

## Proposed Solution

BaraatDispatch is an event-driven wedding transportation coordination platform designed to recover automatically from unexpected travel disruptions.

The platform uses constraint-based optimization to assign guest groups to vehicles while considering passenger capacity, luggage requirements, guest readiness, accessibility needs, waiting-time limits and vehicle availability.

When an arrival changes, BaraatDispatch identifies affected journeys and generates a revised transportation plan that minimizes disruption to existing commitments. Active journeys are protected through version-controlled database transactions, preventing conflicting assignments during concurrent driver and coordinator actions.

Its Warm Wait experience helps guests coordinate their departure from indoor waiting areas with the arrival of their assigned vehicle. Private mobile-friendly pickup links provide relevant updates without requiring an application installation.

The platform also explains each scheduling decision, identifies situations where no feasible allocation exists and provides coordinators with actionable alternatives.

BaraatDispatch uses AWS Lambda, Amazon DynamoDB, Amazon EventBridge, Amazon API Gateway and AWS Amplify to deliver a serverless, event-driven solution for managing transportation uncertainty during winter weddings.

## Core Innovation

**Constraint-aware schedule repair that simultaneously considers arrival uncertainty, guest waiting, existing commitments and concurrent real-world actions.**

---

# 20. My final recommendation

I would evaluate the project's potential as follows. These are my subjective design assessments, independent of the official judging panel.

| Dimension | Original idea | Refined idea |
|---|---:|---:|
| Winter relevance | 8/10 | 10/10 |
| Originality | 7/10 | 9/10 |
| Algorithmic depth | 8/10 | 9.5/10 |
| Distributed systems depth | 8/10 | 9.5/10 |
| Human impact | 7/10 | 9.5/10 |
| Demonstration potential | 8/10 | 9.5/10 |
| Feasibility within remaining time | 7/10 | 8/10 with P0 scope |

One additional detail relevant to you as a **2028 graduate from IIIT Una** is that your graduation year falls within the published Amazon fast-track interview eligibility window. The detailed rules specify that student verification must already be complete before the hackathon for fast-track eligibility, even though ordinary participation verification can happen later. Winning and interview shortlisting are separate decisions. ([wemakedevs.org](https://www.wemakedevs.org/aws/rules?utm_source=chatgpt.com))

The rules also require a public repository, a short writeup, disclosure of AI coding tools used and a public or unlisted YouTube video running under three minutes.

---

## The three things I would personally prioritize above everything else

1. **Warm Wait** — Gives the project an emotional, winter-specific purpose.
2. **Minimal-disruption optimization** — Demonstrates your algorithmic and competitive programming ability.
3. **Concurrent driver protection** — Demonstrates your understanding of real backend engineering.

Build these three exceptionally well, connect them through a polished fog simulator and demonstrate their behavior using actual AWS transactions.

That gives BaraatDispatch a clear identity, a credible engineering challenge and a memorable story. No project can guarantee a hackathon victory, but this is the version of your idea I would pursue for Winter Hacks.
