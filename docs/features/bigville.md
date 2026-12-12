# Bigville integration

Bigville is a separate project and repository:

<https://github.com/ozmalabs/bigville>

Its standalone checkout is `/home/matt/ozmadev/bigville` in the development
workspace. It owns the village world, domain data, seeds, agent backends,
game client, assets, reports, and Bigville-specific tests.

Ocelot is the substrate project. It no longer owns a second Bigville world or
viewer. Any future Ocelot integration belongs at an explicit backend or graph
adapter boundary; it must not import Bigville's implementation back into the
substrate repository.

The historical design and experiment notes remain under
`docs/research/bigville/` for provenance. They are documentation, not a second
runtime implementation.

## Backend compatibility exercise

Keep the world, data and scenario definitions with Bigville. Exchange a small
versioned observation, action request and receipt through the Ocelot adapter.
Provide a disposable transcript with a repeated event, a changed entity
incarnation and a missing response.

Verify world-local identity, monotonic revision handling, explicit uncertainty
and a single external effect on replay. Compare the same event sequence before
and after restart. Measure serialized bytes and graph changes per turn. Test the
independent backend and integrated world separately.

## Outstanding adapter regressions

At `b7fda1c9` four cases in [the adapter
suite](../../tests/test_bigville_ocelot_adapter.py) failed locally. Preserve the
input and graph-selected identity before changing either side. Check weather
wording against the declared rendering contract separately from action
selection.

For duplicate action tuples, trace the selected object ID, destination and extra
fields through emission. Compare the real village discriminator with the
synthetic duplicate case. For hunger, compare observation ingress, choice and
receipt before and after changing the single input. Keep the decision
graph-native. A Python override would invalidate the comparison.
