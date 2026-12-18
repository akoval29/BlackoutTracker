const {scoped} = require('./response');
const roots = require('./locations.json').locations.filter(row => !row.parent);

function alertRegions(body) {
  if (body.stale || !body.available || !body.detailsAvailable || roots.length !== 27)
    throw Error('Incomplete country snapshot');
  return roots.map(({uid}) => {
    const data = scoped(body, uid);
    if (!data.detailsAvailable || data.regions.length !== 1) throw Error('Unknown territory');
    const items = data.alerts.filter(a => a.alert_type === 'air_raid' && !a.finished_at)
      .map(a => [a.location_uid, a.location_oblast_uid, a.alert_level, a.started_at,
        a.threats.filter(t => !t.finished_at).map(t => [t.threat_type, t.started_at])]);
    return [uid, [uid, data.regions[0].status, items]];
  });
}
module.exports = {alertRegions};
