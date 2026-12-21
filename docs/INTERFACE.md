# Reading a decision

1. **Inspect the evidence first.** The banner states the data mode. Open Sources & methods for acquisition dates, supported scales and origin. The evidence view separates the outer spatial folds from the 1 km exclusion test.
2. **Find a listing.** Filter by total budget in TL, area in m², zoning and map class. Ranking combines discount, access, slope and site characteristics. Weight sensitivity and price uncertainty answer different questions.
3. **Compare equivalent quantities.** In the generated example S0310 asks 558,000 TL for 275 m². Its asking rate is 2,029.09 TL/m². The held-out estimate is 2,966.28 TL/m². The default reference cell gives 2,981.02 TL/m² for a different, 500 m² residential profile. The full fit at the listing gives 2,307.89 TL/m². It saw the listing during training. Use the held-out comparison for evaluating that observation.
4. **Test a scenario.** Raising the generated sample's emsal from 0.8 to 2.0 changes the full model estimate by about 35.6%. This is a model response, without causal or legal significance. The ±15% label threshold is a decision rule, not a statistical interval.
5. **Explore terrain.** Select 3D, change tilt and bearing, adjust exaggeration or return north. Zoom reveals context while the price grid retains its original support. Return to 2D to compare layers. Devices without WebGL 2 or a usable terrain response retain the plan view.
6. **Try an update.** Download the example CSV or GeoJSON in the update view, validate, train and compare versions. The server separates browser sessions. Results are held in memory, expire and revert on server restart. Export results before closing. Use generated examples only on shared deployments.

The standalone backend computes features, joins, predictions, scenario values, class counts, index and exports locally. Loss of GPU support affects display only. No parcel boundary, surveyed grade, market confidence interval or land-use entitlement can be read from this map.
