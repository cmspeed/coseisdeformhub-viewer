// The archive's catalog (catalog.json at the archive root, made by coseis-sar) as the page's two
// product sets: viewerSets(catalog, hidden) -> { production, urgent }, each { events, ... } with
// one entry per event that has products in that set. hidden: dataset ids left out of the viewer.
(function (root) {
    const DOUBLET_DM = 0.3;  // magnitude difference below which two earthquakes are a doublet
    const MIN_MAG = 6.0, MAX_DEPTH_KM = 40;  // the archive's criteria, for the "not planned" note

    const ymd = d => d.replace(/-/g, '');
    const ms = t => Date.parse(t);
    const pad3 = n => String(n).padStart(3, '0');
    const folderTitle = path => path.split('/')[2].replace(/_[^_]+$/, '');

    function km(a, b) {
        const r = x => x * Math.PI / 180;
        const h = Math.sin(r(b.latitude - a.latitude) / 2) ** 2
            + Math.cos(r(a.latitude)) * Math.cos(r(b.latitude)) * Math.sin(r(b.longitude - a.longitude) / 2) ** 2;
        return 2 * 6371 * Math.asin(Math.sqrt(h));
    }

    function mainshock(ids, quakes) {  // the largest (ties: the later one)
        return ids.reduce((m, q) => {
            const a = quakes[q], b = quakes[m];
            return (a.magnitude || 0) > (b.magnitude || 0)
                || ((a.magnitude || 0) === (b.magnitude || 0) && ms(a.time) > ms(b.time)) ? q : m;
        });
    }

    function relation(q, main) {
        if (Math.abs((q.magnitude || 0) - (main.magnitude || 0)) <= DOUBLET_DM + 1e-9) return 'doublet partner';
        return ms(q.time) < ms(main.time) ? 'foreshock' : 'aftershock';
    }

    function sarDataset(p, set) {
        const dir = p.orbit_direction;
        const name = `${dir[0].toUpperCase()}${dir.slice(1)} Track ${pad3(p.track)}`;
        const ds = {
            dataset_id: set === 'archive' ? p.job.name : `${folderTitle(p.path)}-${dir[0].toUpperCase()}${pad3(p.track)}`,
            name, url: p.url, satellite: `${p.satellites.post}_${p.satellites.pre}`, track: pad3(p.track),
            orbit_direction: dir, date_range: `${ymd(p.post_date)} - ${ymd(p.pre_date)}`, description: name,
        };
        if (set === 'urgent') {
            ds.product = p.name;
            ds.orbits = p.orbits;
        }
        return ds;
    }

    function opticalDataset(p) {
        return {
            dataset_id: `${folderTitle(p.path)}-OPT`, product: 'optical', satellite: 'Sentinel-2',
            name: 'Optical (Sentinel-2)', description: 'Horizontal displacement, Sentinel-2', url: p.url,
            date_range: `${ymd(p.pre_dates[0])} - ${ymd(p.post_dates[p.post_dates.length - 1])}`,
            recipes: p.recipes,
        };
    }

    function production(p, quakes, archiveIds) {  // the archive version of an urgent product
        if (p.archive_status === 'available' && p.archive_product) {
            const a = p.archive_product, hit = archiveIds[a.path];
            const note = a.same_pair ? 'Same dates, precise orbits'
                : `Precise orbits, historic-mode pair ${hit ? hit.date_range.replace(' - ', ' / ') : ''}`;
            return { status: 'available', event_id: a.event_id, dataset_id: hit ? hit.dataset_id : null,
                     url: hit ? hit.url : null, same_pair: a.same_pair, note };
        }
        if (p.archive_status === 'pending') {
            return { status: 'pending', note: 'Waiting for precise orbits (about 3 weeks after the post-event image)' };
        }
        const qs = p.contributing_events.map(c => quakes[c.event_id]).filter(Boolean);
        const big = qs.filter(q => q.magnitude >= MIN_MAG);
        const why = !big.length ? `below the archive's criteria (M ${MIN_MAG.toFixed(1)} or larger)`
            : Math.min(...big.map(q => q.depth_km)) > MAX_DEPTH_KM ? `deeper than the archive's criteria (${MAX_DEPTH_KM} km)`
            : 'no historic-mode pair on this track';
        return { status: 'not_planned', note: `Not planned: ${why}` };
    }

    function buildSet(catalog, set, hidden) {
        const quakes = Object.fromEntries(catalog.events.map(e => [e.event_id, e]));
        const archiveIds = {};  // archive SAR datasets by product path (urgent products link to them)
        catalog.events.forEach(e => ((e.products || {}).archive || {}).sar?.forEach(p => {
            archiveIds[p.path] = sarDataset(p, 'archive');
        }));
        const events = [];
        catalog.events.forEach(e => {
            const group = (e.products || {})[set] || {};
            const items = [...(group.sar || []).map(p => [p, sarDataset(p, set)]),
                           ...(group.optical || []).map(p => [p, opticalDataset(p)])]
                .filter(([, ds]) => !hidden.has(ds.dataset_id));
            if (!items.length) return;
            const ids = [...new Set(items.flatMap(([p]) => p.contributing_events.map(c => c.event_id)))]
                .filter(id => id !== e.event_id && quakes[id]);
            const datasets = items.map(([p, ds]) => {
                if (ids.length) ds.contains_events = p.contributing_events.map(c => c.event_id);
                if (set === 'urgent') ds.production = production(p, quakes, archiveIds);
                return ds;
            }).sort((a, b) => (a.product === 'optical') - (b.product === 'optical')
                || a.orbit_direction?.localeCompare(b.orbit_direction) || a.track?.localeCompare(b.track));
            const bb = items.map(([p]) => p.bbox);
            const ev = {
                event_id: e.event_id, name: `${e.time.slice(0, 4)} ${e.title}`, magnitude: e.magnitude,
                date: e.time.slice(0, 10), location: e.title, epicenter: { lat: e.latitude, lon: e.longitude },
                bounds: { lon_min: Math.min(...bb.map(b => b[0])), lon_max: Math.max(...bb.map(b => b[2])),
                          lat_min: Math.min(...bb.map(b => b[1])), lat_max: Math.max(...bb.map(b => b[3])) },
                datasets, metadata: { depth_km: e.depth_km, usgs_event_url: e.usgs_url, pager_alert: e.pager_alert },
                has_model: false,
            };
            if (group.optical?.length) ev.has_optical = true;
            if (!group.sar?.length) ev.optical_only = true;
            if (set === 'urgent') ev.folder = items[0][0].path.split('/').slice(0, 3).join('/');
            if (ids.length) {
                const main = mainshock([e.event_id, ...ids], quakes), m = quakes[main];
                const notes = Object.fromEntries((e.related_events || []).filter(r => r.note).map(r => [r.event_id, r.note]));
                if (main !== e.event_id) {
                    ev.sequence_role = relation(e, m);
                    ev.mainshock_id = main;
                }
                ev.related_events = ids.map(id => {  // relation to the mainshock; time and distance from this event
                    const q = quakes[id];
                    const r = {
                        event_id: id, name: q.title, magnitude: q.magnitude,
                        time: q.time.replace('T', ' ').replace('Z', ' UTC'),
                        relation: id === main ? 'mainshock' : relation(q, m),
                        hours_from_mainshock: Math.round((ms(q.time) - ms(e.time)) / 3.6e5) / 10,
                        distance_km: Math.round(km(q, e)), epicenter: { lat: q.latitude, lon: q.longitude },
                        depth_km: q.depth_km, usgs_event_url: q.usgs_url,
                    };
                    if (notes[id] || q.note) r.note = notes[id] || q.note;
                    return r;
                }).sort((a, b) => a.hours_from_mainshock - b.hours_from_mainshock);
            }
            events.push(ev);
        });
        const listed = new Set(events.map(e => e.event_id));
        const byId = Object.fromEntries(events.map(e => [e.event_id, e]));
        events.forEach(ev => (ev.related_events || []).forEach(r => {
            r.has_own_entry = listed.has(r.event_id);
            if (!r.has_own_entry) return;
            const n = ev.datasets.filter(d => (d.contains_events || []).includes(r.event_id)).length;
            (byId[r.event_id].included_in ||= []).push(
                { event_id: ev.event_id, name: ev.location, relation: r.relation, datasets: n });
        }));
        const out = { events, total_events: events.length,
                      total_datasets: events.reduce((n, e) => n + e.datasets.length, 0) };
        if (set === 'urgent') {
            const rank = { pending: 0, available: 1, not_planned: 2 };
            const notes = { pending: 'Pending: made once precise orbits exist, about 3 weeks after each post-event image',
                            available: 'Available in the Archive tab' };
            out.production_counts = { pending: 0, available: 0, not_planned: 0 };
            events.forEach(ev => {
                ev.datasets.forEach(d => out.production_counts[d.production.status]++);
                const status = ev.datasets.map(d => d.production.status).sort((a, b) => rank[a] - rank[b])[0];
                ev.production = { status, note: notes[status] || ev.datasets[0].production.note };
            });
        }
        return out;
    }

    function viewerSets(catalog, hidden = new Set()) {
        return { production: buildSet(catalog, 'archive', hidden), urgent: buildSet(catalog, 'urgent', hidden) };
    }

    root.viewerSets = viewerSets;
    if (typeof module !== 'undefined') module.exports = { viewerSets };
})(typeof window !== 'undefined' ? window : globalThis);
