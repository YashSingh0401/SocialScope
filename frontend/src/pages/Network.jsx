import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import CytoscapeGraph from '../network/CytoscapeGraph';
import { useFilters } from '../context/FilterContext';

export default function Network({ networkData, isLoading = false, errorNotice = '', onNavigate }) {
  const { datasetVersion } = useFilters();
  const [selectedNode, setSelectedNode] = useState(null);
  const [showTableAlt, setShowTableAlt] = useState(false);

  const metrics = networkData?.metrics || {};
  const nodes = networkData?.elements?.nodes || [];
  const edges = networkData?.elements?.edges || [];

  const totalNodes = metrics.total_nodes ?? nodes.length;
  const totalEdges = metrics.total_edges ?? edges.length;
  const communitiesCount = metrics.communities_count ?? 0;
  const explicitEdges = networkData?.explicit_edges_count ?? metrics.explicit_edges_count ?? 0;
  const inferredEdges = networkData?.inferred_edges_count ?? metrics.inferred_edges_count ?? 0;
  const missingActors = networkData?.missing_actors_count ?? metrics.missing_actors_count ?? 0;

  const evidenceRows = edges.slice(0, 20).map((e) => {
    const d = e.data || {};
    const kinds = (d.kinds || []).join(', ');
    const isExplicit = (d.kinds || []).some((k) => ['reply', 'share', 'mention'].includes(k));
    return {
      cells: [
        <span key="1"><code>{d.source}</code> → <code>{d.target}</code></span>,
        <span key="2" className="platform-pill">{kinds || 'interaction'} ({isExplicit ? 'explicit' : 'inferred'})</span>,
        <span key="3" className="tabular-nums">Weight: {d.weight ?? 1}</span>,
      ],
    };
  });

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Recorded actor & hashtag graph</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Explicit links: {explicitEdges} · Inferred hashtag links: {inferredEdges} · Missing actor records: {missingActors}
          </span>
        </div>
        <div className="view-controls">
          <button
            type="button"
            className={`btn-toggle-view ${!showTableAlt ? 'active' : ''}`}
            onClick={() => setShowTableAlt(false)}
          >
            Graph
          </button>
          <button
            type="button"
            className={`btn-toggle-view ${showTableAlt ? 'active' : ''}`}
            onClick={() => setShowTableAlt(true)}
          >
            Table alternative
          </button>
        </div>
      </div>

      {nodes.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No interaction graph nodes</div>
          <p className="empty-data-desc">Ingest events with actors, mentions, replies, or hashtags to populate the graph.</p>
        </div>
      ) : !showTableAlt ? (
        <div style={{ height: '380px', border: '1px solid var(--color-border)', borderRadius: '6px', overflow: 'hidden' }}>
          <CytoscapeGraph
            elements={networkData?.elements}
            onNodeClick={(nodeData) => setSelectedNode(nodeData)}
          />
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Network nodes table">
            <thead>
              <tr>
                <th>Node</th>
                <th>Type</th>
                <th>Platform</th>
                <th>PageRank</th>
                <th>Community</th>
              </tr>
            </thead>
            <tbody>
              {nodes.slice(0, 30).map((n, i) => {
                const d = n.data || {};
                return (
                  <tr key={i} onClick={() => setSelectedNode(d)} className="clickable">
                    <td><code>{d.label || d.id}</code></td>
                    <td>{d.type}</td>
                    <td>{d.platform}</td>
                    <td className="tabular-nums">{Number(d.pagerank || 0).toFixed(4)}</td>
                    <td className="tabular-nums">{d.community}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h4 className="section-headline">Selected node & top influencers</h4>
      {selectedNode ? (
        <div className="inspector-box">
          <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>
            {selectedNode.label || selectedNode.id}
          </strong>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '6px' }}>
            <div>Type: {selectedNode.type} · Platform: {selectedNode.platform}</div>
            <div>PageRank: {Number(selectedNode.pagerank || 0).toFixed(4)}</div>
            <div>Betweenness: {Number(selectedNode.betweenness || 0).toFixed(4)}</div>
            <div>Community: {selectedNode.community} {selectedNode.is_bridge ? '(Bridge node)' : ''}</div>
          </div>
        </div>
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          Click a graph node or table row to inspect centrality metrics.
        </div>
      )}

      {(metrics.top_influencers || []).slice(0, 4).map((inf, idx) => (
        <div key={idx} className="inspector-box">
          <code style={{ fontSize: '11.5px' }}>{inf.node}</code>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            PageRank: {Number(inf.score || 0).toFixed(4)}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/network</span>
          <span className="section-kicker">Interaction Topology</span>
        </div>
        <h1 className="screen-title">Network Analysis</h1>
        <p className="screen-subtitle">
          Directed interaction graph showing explicit links separately from inferred hashtag co-occurrences.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Communities: ${communitiesCount}`]}
        coverageLabel={`Explicit: ${explicitEdges} | Inferred: ${inferredEdges} | Missing actors: ${missingActors}`}
        errorNotice={errorNotice}
        isLoading={isLoading}
        metricCards={[
          { label: 'Nodes', value: totalNodes, sub: `${communitiesCount} communities` },
          { label: 'Explicit edges', value: explicitEdges, sub: `of ${totalEdges} total` },
          { label: 'Missing actors', value: missingActors, sub: `${inferredEdges} inferred links` },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Source → Target', 'Link Kind (Explicit / Inferred)', 'Weight']}
        evidenceRows={evidenceRows}
        evidenceTitle="Recorded relationships"
      />
    </div>
  );
}
