/* 主线雷达 v2.0 · Full-Market Auto-Discovery Frontend Controller */

const state = {
  data: null,
  selectedCode: null,
  verdictFilter: 'all',
  dragonFilters: { role: 'all', sector: 'all', q: '' },
  poolTab: 'zt',
  newsFilters: { region: 'all', level: 'all', sector: 'all', q: '' },
  calFilters: { region: 'all', impact: 'all' },
};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add('hidden'), 2800);
}

function escapeHtml(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function fmtPct(v) {
  const n = Number(v);
  return Number.isNaN(n) ? '--' : `${n > 0 ? '+' : ''}${n.toFixed(2)}%`;
}

function pctClass(v) {
  const n = Number(v);
  return n > 0 ? 'text-up' : n < 0 ? 'text-down' : 'text-muted';
}

function fmtShortTime(iso) {
  if (!iso) return '--';
  return iso.replace('T', ' ').slice(5, 16);
}

function daysUntil(dateStr) {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const [y, m, d] = dateStr.split('-').map(Number);
  return Math.round((new Date(y, m - 1, d) - today) / 86400000);
}

function verdictMeta(verdict) {
  if (verdict === 'TRUE_MAINLINE') return { cls: 'verdict-true', color: 'var(--up)' };
  if (verdict === 'WATCH_CANDIDATE') return { cls: 'verdict-watch', color: 'var(--amber)' };
  return { cls: 'verdict-fake', color: 'var(--ink-muted)' };
}

function roleTagClass(role) {
  if (role === 'core_dragon') return 'tag-up';
  if (role === 'crossing_dragon') return 'tag-crossing';
  if (role === 'catchup_dragon') return 'tag-amber';
  return 'tag-zhongjun';
}

function switchTab(target) {
  document.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === target));
  document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `panel-${target}`));
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function loadLiveData(showFeedback = false) {
  try {
    const res = await fetch(`./data/live_data.json?t=${Date.now()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    state.data = await res.json();
    if (!state.selectedCode && state.data.sectors?.length) {
      state.selectedCode = state.data.sectors[0].code;
    }
    populateDragonSectorOptions();
    renderAll();
    if (showFeedback) showToast(`已刷新全市场数据（更新于 ${state.data.updated_at_cst}）`);
  } catch (err) {
    showToast(`数据加载失败：${err.message}`);
  }
}

function populateDragonSectorOptions() {
  const sel = $('dragonSectorSelect');
  const dragons = state.data?.dragon_stocks || [];
  const uniqueSectors = [...new Set(dragons.map((d) => d.sector_name).filter(Boolean))];
  const prev = sel.value || 'all';
  sel.innerHTML = `<option value="all">全部行业/板块 (${dragons.length})</option>` +
    uniqueSectors.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join('');
  sel.value = uniqueSectors.includes(prev) ? prev : 'all';
  state.dragonFilters.sector = sel.value;
}

function renderAll() {
  const d = state.data;
  if (!d) return;

  $('updatedAtDisplay').textContent = d.updated_at_cst || '--';
  $('tradeDateLabel').textContent = `数据交易日 ${d.trade_date || '--'} · 更新`;
  const snap = d.snapshot;
  if (snap) {
    $('idxSh').textContent = Number(snap.sh_index).toFixed(2);
    $('chgSh').textContent = fmtPct(snap.sh_change);
    $('chgSh').className = `tape-chg mono ${pctClass(snap.sh_change)}`;
    $('idxSz').textContent = Number(snap.sz_index).toFixed(2);
    $('chgSz').textContent = fmtPct(snap.sz_change);
    $('chgSz').className = `tape-chg mono ${pctClass(snap.sz_change)}`;
    $('idxCyb').textContent = Number(snap.cyb_index).toFixed(2);
    $('chgCyb').textContent = fmtPct(snap.cyb_change);
    $('chgCyb').className = `tape-chg mono ${pctClass(snap.cyb_change)}`;
    $('idxKc50').textContent = Number(snap.kc50_index).toFixed(2);
    $('chgKc50').textContent = fmtPct(snap.kc50_change);
    $('chgKc50').className = `tape-chg mono ${pctClass(snap.kc50_change)}`;

    $('turnoverVal').textContent = `${Number(snap.total_turnover_trillion).toFixed(2)} 万亿`;
    $('tradeDateVal').textContent = d.trade_date || '--';
    $('limitUpVal').textContent = `${snap.limit_up_count} 涨停 / ${snap.limit_down_count || 0} 跌停`;
    $('brokenRateVal').textContent = `炸板 ${snap.broken_count || 0} 家 (${snap.broken_board_rate}%)`;
    $('highestBoardVal').textContent = snap.highest_board;
    $('cyclePhaseVal').textContent = snap.cycle_phase;
    $('posCapVal').textContent = `建议≤${snap.max_position_pct}%`;
    $('cycleBadge').textContent = `${snap.cycle_phase} · ${snap.cycle_badge}`;
    $('disciplineTip').textContent = snap.discipline_tip;
  }

  const sectors = d.sectors || [];
  const dragons = d.dragon_stocks || [];
  const pools = d.market_pools || { zt: [], zb: [], dt: [] };

  $('cntMainlines').textContent = sectors.length;
  $('cntDragons').textContent = dragons.length;
  $('cntZtPool').textContent = pools.zt.length;
  $('poolCntZt').textContent = pools.zt.length;
  $('poolCntZb').textContent = pools.zb.length;
  $('poolCntDt').textContent = pools.dt.length;

  $('sumTrue').textContent = sectors.filter((s) => s.verdict === 'TRUE_MAINLINE').length;
  $('sumWatch').textContent = sectors.filter((s) => s.verdict === 'WATCH_CANDIDATE').length;
  $('sumFake').textContent = sectors.filter((s) => s.verdict === 'FAKE_MAINLINE').length;
  $('cntNews').textContent = (d.news || []).length;
  $('cntCalendar').textContent = (d.calendar || []).length;

  $('cntRoleCore').textContent = dragons.filter((x) => x.role === 'core_dragon').length;
  $('cntRoleCross').textContent = dragons.filter((x) => x.role === 'crossing_dragon').length;
  $('cntRoleCatch').textContent = dragons.filter((x) => x.role === 'catchup_dragon').length;
  $('cntRoleZj').textContent = dragons.filter((x) => x.role === 'zhongjun').length;

  renderSectorCards();
  renderSectorDetail();
  renderDragonMatrix();
  renderMarketBoardsAndPools();
  renderNewsList();
  renderCalendar();
  renderCrawlerMonitor();
}

function renderSectorCards() {
  const sectors = (state.data?.sectors || []).filter((s) =>
    state.verdictFilter === 'all' ? true : s.verdict === state.verdictFilter
  );
  const container = $('sectorCards');
  if (!sectors.length) {
    container.innerHTML = `<div class="card"><p class="text-muted">当前筛选下暂无板块。</p></div>`;
    return;
  }
  if (!sectors.some((s) => s.code === state.selectedCode)) {
    state.selectedCode = sectors[0].code;
    renderSectorDetail();
  }

  container.innerHTML = sectors.map((sec) => {
    const vm = verdictMeta(sec.verdict);
    const dims = [
      { k: '抗分歧', v: sec.anti_divergence_score, m: 25 },
      { k: '容量中军', v: sec.capital_capacity_score, m: 25 },
      { k: '梯队高切', v: sec.echelon_rotation_score, m: 20 },
      { k: '大盘共振', v: sec.index_resonance_score, m: 15 },
      { k: '逻辑热度', v: sec.logic_ceiling_score, m: 15 },
    ];
    return `
      <article class="sector-card ${sec.code === state.selectedCode ? 'selected' : ''}" data-code="${escapeHtml(sec.code)}">
        <div class="sector-card-top">
          <div>
            <h3 class="sector-name">${escapeHtml(sec.name)}</h3>
            <div class="sector-stage">${escapeHtml(sec.stage)} · 5日 <span class="mono ${pctClass(sec.change_d5)}">${fmtPct(sec.change_d5)}</span> · 涨股比 <span class="mono">${escapeHtml(sec.zgb || '--')}</span></div>
          </div>
          <div class="score-box">
            <span class="score-num mono" style="color:${vm.color}">${sec.total_score.toFixed(1)}</span>
            <span class="verdict-stamp ${vm.cls}">${escapeHtml(sec.verdict_label)}</span>
          </div>
        </div>
        <div class="sector-metrics">
          <div class="metric-cell"><span>当日涨跌</span><strong class="mono ${pctClass(sec.daily_change)}">${fmtPct(sec.daily_change)}</strong></div>
          <div class="metric-cell"><span>成交额 / 占比</span><strong class="mono">${sec.turnover_bn}亿 (${sec.turnover_share}%)</strong></div>
          <div class="metric-cell"><span>实盘涨停</span><strong class="mono">${sec.limit_up_count} 家</strong></div>
          <div class="metric-cell"><span>领涨标杆</span><strong>${escapeHtml(sec.max_board_height)}</strong></div>
        </div>
        <div class="mini-bars">
          ${dims.map((d) => `
            <div class="mini-bar-item">
              <span class="mini-bar-label">${d.k}</span>
              <div class="mini-bar-track"><div class="mini-bar-fill" style="width:${Math.round((d.v / d.m) * 100)}%;background:${vm.color}"></div></div>
            </div>`).join('')}
        </div>
      </article>`;
  }).join('');

  container.querySelectorAll('.sector-card').forEach((card) => {
    card.addEventListener('click', () => {
      state.selectedCode = card.dataset.code;
      renderSectorCards();
      renderSectorDetail();
    });
  });
}

function buildRadarSVG(dims, color) {
  const size = 216, cx = 108, cy = 112, r = 72;
  const pt = (i, rad) => {
    const a = (Math.PI * 2 * i) / 5 - Math.PI / 2;
    return [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
  };
  const rings = [0.25, 0.5, 0.75, 1].map((k) =>
    `<polygon points="${dims.map((_, i) => pt(i, r * k).join(',')).join(' ')}" fill="none" stroke="var(--border)" stroke-width="1"/>`
  ).join('');
  const axes = dims.map((d, i) => {
    const [x, y] = pt(i, r);
    const [lx, ly] = pt(i, r + 22);
    return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-width="1"/>
            <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle" dominant-baseline="middle" font-size="11" fill="var(--ink-secondary)" font-weight="600">${d.short}</text>`;
  }).join('');
  const pts = dims.map((d, i) => pt(i, r * (d.score / d.max)).join(',')).join(' ');
  const dots = dims.map((d, i) => {
    const [x, y] = pt(i, r * (d.score / d.max));
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5" fill="${color}"/>`;
  }).join('');
  return `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}">${rings}${axes}<polygon points="${pts}" fill="${color}" fill-opacity="0.18" stroke="${color}" stroke-width="2"/>${dots}</svg>`;
}

function renderSectorDetail() {
  const panel = $('sectorDetailPanel');
  const sectors = state.data?.sectors || [];
  const sec = sectors.find((s) => s.code === state.selectedCode) || sectors[0];
  if (!sec) return;

  const vm = verdictMeta(sec.verdict);
  const dims = [
    { label: '抗分歧修复力', short: '抗分歧', score: sec.anti_divergence_score, max: 25 },
    { label: '资金容量与中军共振', short: '容量中军', score: sec.capital_capacity_score, max: 25 },
    { label: '梯队完整与高低切', short: '梯队高切', score: sec.echelon_rotation_score, max: 20 },
    { label: '大盘共振与虹吸效应', short: '大盘共振', score: sec.index_resonance_score, max: 15 },
    { label: '逻辑天花板与催化热度', short: '逻辑热度', score: sec.logic_ceiling_score, max: 15 },
  ];
  const leaders = sec.leaders || {};
  const leaderEntries = [
    { role: '主线核心龙头', cls: 'tag-up', obj: leaders.core_dragon },
    { role: '补涨龙', cls: 'tag-amber', obj: leaders.catchup_dragon },
    { role: '容量中军', cls: 'tag-zhongjun', obj: leaders.zhongjun },
    { role: '穿越龙', cls: 'tag-crossing', obj: leaders.crossing_dragon },
  ].filter((x) => x.obj);

  panel.innerHTML = `
    <div class="detail-header">
      <div>
        <h3>${escapeHtml(sec.name)}</h3>
        <div class="sector-stage">${escapeHtml(sec.stage)} · 当日 <span class="mono ${pctClass(sec.daily_change)}">${fmtPct(sec.daily_change)}</span> · 5日 <span class="mono ${pctClass(sec.change_d5)}">${fmtPct(sec.change_d5)}</span> · 20日 <span class="mono ${pctClass(sec.change_d20)}">${fmtPct(sec.change_d20)}</span></div>
      </div>
      <div class="score-box">
        <span class="score-num mono" style="color:${vm.color}">${sec.total_score.toFixed(1)}<small style="font-size:12px;color:var(--ink-muted)">/100</small></span>
        <span class="verdict-stamp ${vm.cls}">${escapeHtml(sec.verdict_label)}</span>
      </div>
    </div>
    <div class="detail-visual-grid">
      <div class="radar-wrap">${buildRadarSVG(dims, vm.color)}</div>
      <div class="dim-breakdown">
        ${dims.map((d) => `
          <div>
            <div class="dim-row-head"><span>${d.label}</span><strong class="mono">${d.score} / ${d.max}</strong></div>
            <div class="dim-track"><div class="dim-fill" style="width:${Math.round((d.score / d.max) * 100)}%;background:${vm.color}"></div></div>
          </div>`).join('')}
      </div>
    </div>
    <div class="detail-section">
      <div class="section-head" style="margin-bottom:8px;">
        <h4 style="margin:0;">自动识别四维龙头梯队</h4>
        <button id="btnJumpDragons" class="btn btn-ghost btn-sm" type="button">查看全市场龙头矩阵 →</button>
      </div>
      <div class="leaders-grid">
        ${leaderEntries.map(({ role, cls, obj }) => `
          <div class="leader-box">
            <span class="tag-pill ${cls}" style="padding:1px 6px;font-size:11px;">${role}</span>
            <div class="leader-name" style="margin-top:5px;">${escapeHtml(obj.name)} <span class="mono text-muted" style="font-size:11px">${escapeHtml(obj.code || '')}</span></div>
            ${obj.price > 0 ? `
              <div class="leader-quote-row mono">
                <strong>¥${Number(obj.price).toFixed(2)}</strong>
                <span class="${pctClass(obj.pct)}"><strong>${fmtPct(obj.pct)}</strong></span>
                <span class="text-muted">${obj.turnover_yi > 0 ? `${obj.turnover_yi}亿` : ''}</span>
              </div>` : ''}
            <div class="leader-tag" style="margin-top:3px;">${escapeHtml(obj.tag || '')}</div>
          </div>`).join('')}
      </div>
    </div>
    <div class="detail-section">
      <h4>催化逻辑与全市场量化判定依据</h4>
      <p class="verdict-note"><strong>新闻催化：</strong>${escapeHtml(sec.catalyst)}</p>
      <p class="verdict-note"><strong>量化依据：</strong>${escapeHtml(sec.verdict_reason)}</p>
      <div class="action-box"><strong>操作预案：</strong>${escapeHtml(sec.action_guide)}</div>
      <div class="risk-box"><strong>风险警示：</strong>${escapeHtml(sec.risk_warning)}</div>
    </div>
    <div class="detail-section">
      <h4>多周期资金与盘面轨迹</h4>
      <ul class="div-log">
        ${(sec.divergence_log || []).map((it) => `<li><span class="div-date mono">${escapeHtml(it.date)}</span><span>${escapeHtml(it.event)}</span></li>`).join('')}
      </ul>
    </div>
  `;

  const jumpBtn = $('btnJumpDragons');
  if (jumpBtn) {
    jumpBtn.addEventListener('click', () => {
      state.dragonFilters.role = 'all';
      state.dragonFilters.sector = 'all';
      $('dragonSectorSelect').value = 'all';
      renderDragonMatrix();
      switchTab('dragons');
    });
  }
}

function renderDragonMatrix() {
  const { role, sector, q } = state.dragonFilters;
  const items = (state.data?.dragon_stocks || []).filter((st) => {
    if (role !== 'all' && st.role !== role) return false;
    if (sector !== 'all' && st.sector_name !== sector) return false;
    if (q) {
      const hay = `${st.name} ${st.code} ${st.sector_name} ${st.board_tag} ${st.wave_label || ''} ${st.logic}`.toLowerCase();
      if (!hay.includes(q.toLowerCase())) return false;
    }
    return true;
  });

  const grid = $('dragonGrid');
  if (!items.length) {
    grid.innerHTML = `<div class="card"><p class="text-muted">当前筛选条件下暂无匹配的龙头标的。</p></div>`;
    return;
  }

  grid.innerHTML = items.map((st) => `
    <article class="dragon-card">
      <div class="dragon-card-head">
        <div>
          <div class="dragon-title-row">
            <h3 class="dragon-name">${escapeHtml(st.name)}</h3>
            <span class="dragon-code mono">${escapeHtml(st.code)}</span>
          </div>
          <div class="dragon-badges">
            <span class="tag-pill ${roleTagClass(st.role)}">${escapeHtml(st.role_label)}</span>
            ${st.wave_label ? `<span class="tag-pill ${st.wave_label.includes('三波') ? 'tag-up' : 'tag-amber'}">${escapeHtml(st.wave_label)}</span>` : ''}
            <span class="tag-pill tag-neutral">${escapeHtml(st.sector_name)}</span>
            <span class="tag-pill tag-neutral">${escapeHtml(st.board_tag)}</span>
            ${st.fund_yi > 0 ? `<span class="tag-pill tag-neutral mono">封单 ${st.fund_yi}亿</span>` : ''}
          </div>
        </div>
        <div class="dragon-quote">
          <div class="dragon-price mono">${st.price > 0 ? `¥${Number(st.price).toFixed(2)}` : '--'}</div>
          <div class="dragon-pct mono ${pctClass(st.pct)}">${fmtPct(st.pct)}</div>
          <div class="dragon-turn mono">成交 ${st.turnover_yi}亿 · 换手 ${st.hs}%</div>
        </div>
      </div>
      <p class="dragon-logic"><strong>自动识别依据：</strong>${escapeHtml(st.logic)}</p>
      <div class="action-box" style="margin:0;"><strong>短线应对：</strong>${escapeHtml(st.strategy)}</div>
      <div class="risk-box"><strong>风险警示：</strong>${escapeHtml(st.risk)}</div>
    </article>
  `).join('');
}

function renderMarketBoardsAndPools() {
  const boards = state.data?.market_boards || { industry_top: [], concept_top: [] };
  const renderRows = (arr) => arr.map((b) => `
    <tr>
      <td><strong>${escapeHtml(b.name)}</strong></td>
      <td class="mono ${pctClass(b.zdf)}"><strong>${fmtPct(b.zdf)}</strong></td>
      <td class="mono ${pctClass(b.zdf_d5)}">${fmtPct(b.zdf_d5)}</td>
      <td class="mono ${pctClass(b.zdf_d20)}">${fmtPct(b.zdf_d20)}</td>
      <td class="mono">${b.turnover_yi}</td>
      <td class="mono">${escapeHtml(b.zgb)}</td>
      <td>${escapeHtml(b.leader_name)} <span class="mono ${pctClass(b.leader_pct)}">${fmtPct(b.leader_pct)}</span></td>
    </tr>`).join('');

  $('hyRankBody').innerHTML = renderRows(boards.industry_top || []);
  $('gnRankBody').innerHTML = renderRows(boards.concept_top || []);

  const pools = state.data?.market_pools || { zt: [], zb: [], dt: [] };
  const head = $('poolTableHead');
  const body = $('poolTableBody');

  if (state.poolTab === 'zt') {
    head.innerHTML = `<tr><th>代码 / 名称</th><th>连板 / 几天几板</th><th>行业板块</th><th>现价 / 涨幅</th><th>首封时间</th><th>封单(亿)</th><th>成交(亿)</th><th>换手 / 炸板</th></tr>`;
    body.innerHTML = (pools.zt || []).map((s) => `
      <tr>
        <td><strong>${escapeHtml(s.name)}</strong> <span class="mono text-muted">${escapeHtml(s.code)}</span></td>
        <td><span class="tag-pill ${s.lbc >= 3 ? 'tag-up' : (s.days > s.ct && s.ct >= 3 ? 'tag-crossing' : 'tag-neutral')} mono">${s.lbc}连板 · ${s.days}天${s.ct}板</span></td>
        <td>${escapeHtml(s.hybk)}</td>
        <td class="mono">¥${s.price.toFixed(2)} <span class="text-up">${fmtPct(s.pct)}</span></td>
        <td class="mono">${escapeHtml(s.fbt)}</td>
        <td class="mono">${s.fund_yi}</td>
        <td class="mono">${s.amount_yi}</td>
        <td class="mono">${s.hs}% / ${s.zbc}次</td>
      </tr>`).join('') || `<tr><td colspan="8" class="text-muted">暂无涨停数据</td></tr>`;
  } else if (state.poolTab === 'zb') {
    head.innerHTML = `<tr><th>代码 / 名称</th><th>行业板块</th><th>现价 / 涨幅</th><th>首封时间</th><th>炸板次数</th><th>成交(亿)</th></tr>`;
    body.innerHTML = (pools.zb || []).map((s) => `
      <tr>
        <td><strong>${escapeHtml(s.name)}</strong> <span class="mono text-muted">${escapeHtml(s.code)}</span></td>
        <td>${escapeHtml(s.hybk)}</td>
        <td class="mono">¥${s.price.toFixed(2)} <span class="${pctClass(s.pct)}">${fmtPct(s.pct)}</span></td>
        <td class="mono">${escapeHtml(s.fbt)}</td>
        <td class="mono">${s.zbc} 次</td>
        <td class="mono">${s.amount_yi}</td>
      </tr>`).join('') || `<tr><td colspan="6" class="text-muted">暂无炸板数据</td></tr>`;
  } else {
    head.innerHTML = `<tr><th>代码 / 名称</th><th>行业板块</th><th>现价 / 跌幅</th><th>连续跌停天数</th><th>成交(亿)</th></tr>`;
    body.innerHTML = (pools.dt || []).map((s) => `
      <tr>
        <td><strong>${escapeHtml(s.name)}</strong> <span class="mono text-muted">${escapeHtml(s.code)}</span></td>
        <td>${escapeHtml(s.hybk)}</td>
        <td class="mono">¥${s.price.toFixed(2)} <span class="text-down">${fmtPct(s.pct)}</span></td>
        <td class="mono">${s.days} 天</td>
        <td class="mono">${s.amount_yi}</td>
      </tr>`).join('') || `<tr><td colspan="5" class="text-muted">当日无非ST跌停股</td></tr>`;
  }
}

function updateSimulator() {
  const d1 = +$('simD1').value, d2 = +$('simD2').value, d3 = +$('simD3').value, d4 = +$('simD4').value, d5 = +$('simD5').value;
  $('valD1').textContent = `${d1} / 25`;
  $('valD2').textContent = `${d2} / 25`;
  $('valD3').textContent = `${d3} / 20`;
  $('valD4').textContent = `${d4} / 15`;
  $('valD5').textContent = `${d5} / 15`;
  const total = d1 + d2 + d3 + d4 + d5;
  let verdict = 'FAKE_MAINLINE', label = '伪主线 / 轮动支线', veto = '', action = '按轮动支线处理，严禁重仓格局与追高接力，借脉冲逢高兑现。';
  if (total >= 75 && d1 < 12) {
    verdict = 'WATCH_CANDIDATE'; label = '潜在主线（待分歧验证）';
    veto = '触发硬否决：抗分歧修复力 < 12，尚未经过强分歧反包检验，暂不直接定性为确认真主线。';
    action = '轻仓观察核心前排，等经历一次强分歧承接后再加权确认。';
  } else if (total >= 75 && d2 < 10) {
    verdict = 'WATCH_CANDIDATE'; label = '小票抱团（缺大容量中军）';
    veto = '触发硬否决：资金容量与中军共振 < 10，谨防纯情绪退潮踩踏。';
    action = '小仓位博弈，不按大容量主线格局。';
  } else if (total >= 75) {
    verdict = 'TRUE_MAINLINE'; label = '确认真主线';
    action = '围绕核心中军与辨识度龙头，在分歧回踩/弱转强时低吸承接，禁追高潮杂毛。';
  } else if (total >= 58) {
    verdict = 'WATCH_CANDIDATE'; label = '潜在主线 / 分歧观察';
    action = '轻仓观察，等待放量与强分歧修复确认后再升级。';
  }
  const vm = verdictMeta(verdict);
  $('simTotalScore').textContent = total.toFixed(1);
  $('simTotalScore').style.color = vm.color;
  $('simVerdictStamp').textContent = label;
  $('simVerdictStamp').className = `verdict-stamp ${vm.cls}`;
  if (veto) { $('simHardVeto').textContent = veto; $('simHardVeto').classList.remove('hidden'); }
  else { $('simHardVeto').classList.add('hidden'); }
  $('simActionGuide').textContent = action;
}

function feedbackBadge(fb) {
  if (fb === 'CONFIRMED') return `<span class="tag-pill tag-up">盘面强反馈确认</span>`;
  if (fb === 'DIVERGENCE') return `<span class="tag-pill tag-amber">盘面分歧考验中</span>`;
  if (fb === 'FADE_RISK') return `<span class="tag-pill tag-down">偏空/警惕兑现</span>`;
  return `<span class="tag-pill tag-neutral">待开盘盘面验证</span>`;
}

function renderNewsList() {
  const { region, level, sector, q } = state.newsFilters;
  const items = (state.data?.news || []).filter((n) => {
    if (region !== 'all' && n.region !== region) return false;
    if (level !== 'all' && n.importance !== level) return false;
    if (sector !== 'all' && !(n.related_sectors || []).includes(sector)) return false;
    if (q && !(`${n.title} ${n.summary} ${n.source} ${(n.related_sectors || []).join(' ')}`.toLowerCase().includes(q.toLowerCase()))) return false;
    return true;
  });

  const list = $('newsList');
  if (!items.length) {
    list.innerHTML = `<div class="card"><p class="text-muted">没有匹配的国内外财经资讯，请调整筛选条件。</p></div>`;
    return;
  }

  list.innerHTML = items.map((item) => {
    const lvlTag = item.importance === 'S'
      ? `<span class="tag-pill tag-up">S级重磅</span>`
      : item.importance === 'A'
        ? `<span class="tag-pill tag-amber">A级催化</span>`
        : `<span class="tag-pill tag-neutral">B级快讯</span>`;
    const titleHtml = item.url
      ? `<a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>`
      : escapeHtml(item.title);
    return `
      <article class="news-card">
        <div class="news-meta-row">
          <div class="news-badges">
            ${lvlTag}
            <span class="tag-pill tag-neutral">${item.region === 'domestic' ? '国内' : '海外'}</span>
            ${feedbackBadge(item.tape_feedback)}
            <span class="news-time">${escapeHtml(item.source)}</span>
          </div>
          <span class="news-time mono">${fmtShortTime(item.published_at)} CST</span>
        </div>
        <h3 class="news-title">${titleHtml}</h3>
        ${item.summary ? `<p class="news-summary">${escapeHtml(item.summary)}</p>` : ''}
        <div class="news-footer">
          <span class="tape-verify-note"><strong>盘面对照：</strong>${escapeHtml(item.tape_note)}</span>
          <div class="cal-sectors">
            ${(item.related_sectors || []).map((s) => `<span class="tag-pill tag-neutral">${escapeHtml(s)}</span>`).join('')}
          </div>
        </div>
      </article>`;
  }).join('');
}

function renderCalendar() {
  const { region, impact } = state.calFilters;
  const items = (state.data?.calendar || [])
    .map((e) => ({ ...e, days_until: daysUntil(e.event_date) }))
    .filter((e) => e.days_until >= -2)
    .filter((e) => (region === 'all' || e.region === region) && (impact === 'all' || e.impact === impact));

  const wrap = $('calendarTimeline');
  wrap.innerHTML = items.length ? items.map((evt) => `
    <article class="cal-card">
      <div class="cal-date-col">
        <span class="cal-countdown mono ${evt.days_until <= 7 ? 'soon' : 'later'}">${evt.days_until <= 0 ? '今日/近期' : `D-${evt.days_until} 天`}</span>
        <span class="cal-date-main mono">${escapeHtml(evt.event_date)}</span>
        <span class="cal-time mono">${escapeHtml(evt.event_time || '待定')}</span>
      </div>
      <div>
        <div class="cal-body-top">
          <span class="tag-pill ${evt.region === 'domestic' ? 'tag-up' : 'tag-neutral'}">${evt.region === 'domestic' ? '国内大事' : '海外重磅'}</span>
          <span class="tag-pill ${evt.impact === 'high' ? 'tag-amber' : 'tag-neutral'}">${evt.impact === 'high' ? '高影响' : '中影响'}</span>
          <span class="tag-pill tag-neutral">${escapeHtml(evt.category)}</span>
          <span class="tag-pill tag-neutral">窗口：${escapeHtml(evt.window_type)}</span>
        </div>
        <h3 class="cal-title">${escapeHtml(evt.title)}</h3>
        <p class="cal-summary">${escapeHtml(evt.summary)}</p>
        <div class="cal-strategy"><strong>短线博弈预案：</strong>${escapeHtml(evt.game_strategy)}</div>
        <div class="cal-sectors">${(evt.related_sectors || []).map((s) => `<span class="tag-pill tag-neutral">${escapeHtml(s)}</span>`).join('')}</div>
      </div>
    </article>
  `).join('') : `<div class="card"><p class="text-muted">当前筛选范围内暂无财经大事。</p></div>`;
}

function renderCrawlerMonitor() {
  const windows = state.data?.schedule_windows || [];
  $('scheduleWindowsList').innerHTML = windows.map((w) => `
    <div class="window-item">
      <span class="window-time mono">${escapeHtml(w.time)}</span>
      <span>${escapeHtml(w.label)}</span>
    </div>`).join('');

  const stats = Object.entries(state.data?.source_stats || {});
  $('sourceHealthGrid').innerHTML = stats.map(([name, info]) => `
    <div class="source-item">
      <div>
        <div class="source-name">${escapeHtml(name)}</div>
        <div class="source-region">${info.region === 'domestic' ? '国内信源' : '海外信源'}</div>
      </div>
      <span class="tag-pill ${info.ok ? 'tag-up' : 'tag-down'} mono">${info.ok ? `正常 · ${info.count}条` : '异常'}</span>
    </div>`).join('');

  const hist = state.data?.update_history || [];
  const tbody = $('updateHistoryBody');
  if (tbody) {
    tbody.innerHTML = hist.length ? hist.map((h) => `
      <tr>
        <td class="mono">${escapeHtml(h.time_cst)}</td>
        <td class="mono">${escapeHtml(h.trade_date || '--')}</td>
        <td><span class="tag-pill tag-up mono">${escapeHtml(h.sources_ok)}</span></td>
        <td class="mono">${escapeHtml(h.zt_zb_dt || `${h.news_count}条`)}</td>
        <td class="mono">${Number(h.turnover_trillion || 0).toFixed(2)} 万亿</td>
        <td><strong>${escapeHtml(h.top_mainline)}</strong></td>
        <td>${escapeHtml(h.cycle_phase)}</td>
      </tr>
    `).join('') : `<tr><td colspan="7" class="text-muted">暂无历史记录</td></tr>`;
  }
}

function bindEvents() {
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  $('btnThemeToggle').addEventListener('click', () => {
    const isDark = document.documentElement.classList.toggle('dark');
    $('btnThemeToggle').textContent = isDark ? '浅色' : '深色';
    localStorage.setItem('zx_pages_theme', isDark ? 'dark' : 'light');
  });
  if (localStorage.getItem('zx_pages_theme') === 'dark') {
    document.documentElement.classList.add('dark');
    $('btnThemeToggle').textContent = '浅色';
  }

  $('btnReload').addEventListener('click', () => loadLiveData(true));

  $('verdictFilterGroup').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.verdictFilter = btn.dataset.verdict;
      $('verdictFilterGroup').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderSectorCards();
    });
  });

  $('dragonRoleFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.dragonFilters.role = btn.dataset.role;
      $('dragonRoleFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderDragonMatrix();
    });
  });
  $('dragonSectorSelect').addEventListener('change', (e) => {
    state.dragonFilters.sector = e.target.value;
    renderDragonMatrix();
  });
  $('dragonSearchInput').addEventListener('input', (e) => {
    state.dragonFilters.q = e.target.value.trim();
    renderDragonMatrix();
  });

  $('poolTypeFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.poolTab = btn.dataset.pool;
      $('poolTypeFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderMarketBoardsAndPools();
    });
  });

  ['simD1', 'simD2', 'simD3', 'simD4', 'simD5'].forEach((id) => $(id).addEventListener('input', updateSimulator));
  $('btnResetSim').addEventListener('click', () => {
    $('simD1').value = 20; $('simD2').value = 19; $('simD3').value = 15; $('simD4').value = 11; $('simD5').value = 12;
    updateSimulator();
  });

  $('newsRegionFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.newsFilters.region = btn.dataset.region;
      $('newsRegionFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderNewsList();
    });
  });
  $('newsLevelFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.newsFilters.level = btn.dataset.level;
      $('newsLevelFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderNewsList();
    });
  });
  $('newsSectorSelect').addEventListener('change', (e) => {
    state.newsFilters.sector = e.target.value;
    renderNewsList();
  });
  $('newsSearchInput').addEventListener('input', (e) => {
    state.newsFilters.q = e.target.value.trim();
    renderNewsList();
  });

  $('calRegionFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.calFilters.region = btn.dataset.region;
      $('calRegionFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderCalendar();
    });
  });
  $('calImpactFilter').querySelectorAll('.pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.calFilters.impact = btn.dataset.impact;
      $('calImpactFilter').querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === btn));
      renderCalendar();
    });
  });
}

document.addEventListener('DOMContentLoaded', () => {
  bindEvents();
  updateSimulator();
  loadLiveData(false);
});
