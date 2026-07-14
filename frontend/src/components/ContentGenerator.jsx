import { useState } from 'react';
import {
  postFetchTweets, fetchFetchedTweets,
  postBusinessTweets, fetchBusinessTweets,
  postFetchVideos, fetchFetchedVideos,
  postBusinessVideos, fetchBusinessVideos,
  fetchStatus,
} from '../api';

function fmtNum(n) {
  if (n == null) return '0';
  n = Number(n);
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return String(n);
}

export default function ContentGenerator({ showToast }) {
  const [handles, setHandles] = useState('');
  const [bizBrief, setBizBrief] = useState('');
  const [channels, setChannels] = useState('');
  const [vidBrief, setVidBrief] = useState('');
  const [busy, setBusy] = useState(null); // 'tweets' | 'business' | 'videos' | 'videobiz'
  // Results start empty on every page load — a refresh clears the screen.
  const [tweetResult, setTweetResult] = useState(null);
  const [bizResult, setBizResult] = useState(null);
  const [videoFetch, setVideoFetch] = useState(null);
  const [videoGen, setVideoGen] = useState(null);

  const poll = (setResult, fetchFn) => {
    const id = setInterval(async () => {
      const st = await fetchStatus();
      if (!st.running) {
        clearInterval(id);
        setBusy(null);
        if (st.error) { showToast(`Error: ${st.error}`, 'error'); return; }
        setResult(await fetchFn());
        showToast('Done!', 'success');
      }
    }, 2000);
  };

  const runTask = async (kind, postCall, setResult, fetchFn, startMsg) => {
    if (busy) return showToast('Another task is running...', 'error');
    setBusy(kind);
    showToast(startMsg, '');
    try {
      const res = await postCall();
      if (res.status === 'already_running') { showToast('Another task is running...', 'error'); setBusy(null); return; }
      if (res.error) { showToast(res.error, 'error'); setBusy(null); return; }
      poll(setResult, fetchFn);
    } catch (e) { showToast(`Failed: ${e.message}`, 'error'); setBusy(null); }
  };

  const fetchTweets = () => {
    const list = handles.split(/[\s,]+/).map(s => s.trim()).filter(Boolean);
    if (!list.length) return showToast('Add at least one handle', 'error');
    runTask('tweets', () => postFetchTweets(list), setTweetResult, fetchFetchedTweets, 'Fetching tweets...');
  };

  const genBusiness = () => {
    if (!bizBrief.trim()) return showToast('Describe your business first', 'error');
    if (!tweetResult || !(tweetResult.count > 0)) return showToast('Fetch some tweets first', 'error');
    runTask('business', () => postBusinessTweets(bizBrief.trim()), setBizResult, fetchBusinessTweets, 'Writing tweets for your business...');
  };

  const fetchVideos = () => {
    const list = channels.split(/[\s,]+/).map(s => s.trim()).filter(Boolean);
    if (!list.length) return showToast('Add at least one channel', 'error');
    runTask('videos', () => postFetchVideos(list), setVideoFetch, fetchFetchedVideos, 'Fetching last-24h videos + transcribing...');
  };

  const genVideoIdeas = () => {
    if (!vidBrief.trim()) return showToast('Describe your business first', 'error');
    if (!videoFetch || !(videoFetch.count > 0)) return showToast('Fetch some videos first', 'error');
    runTask('videobiz', () => postBusinessVideos(vidBrief.trim()), setVideoGen, fetchBusinessVideos, 'Writing video ideas for your business...');
  };

  const hasTweets = tweetResult && tweetResult.count > 0;
  const hasVideos = videoFetch && videoFetch.count > 0;

  return (
    <div className="pt-6">
      {/* ── TWEETS ── */}
      <SectionTitle>🐦 Tweets</SectionTitle>

      {/* Step 1: fetch */}
      <Step n={1} label="Fetch real tweets from accounts in your market">
        <div className="flex gap-2 flex-wrap">
          <input
            className="flex-1 min-w-[240px] p-2.5 text-sm bg-white border border-gray-200 rounded-lg focus:outline-none focus:border-blue-400"
            placeholder="@naval, @balajis"
            value={handles}
            onChange={e => setHandles(e.target.value)}
          />
          <Btn busy={busy === 'tweets'} disabled={!!busy} onClick={fetchTweets} idle="⚡ Fetch Tweets" working="Fetching..." />
        </div>
        {tweetResult && (
          <FetchedTweets result={tweetResult} />
        )}
      </Step>

      {/* Step 2: generate for business */}
      <Step n={2} label="Describe your business — the LLM uses the fetched tweets to write tweets for you">
        <textarea
          className="w-full min-h-[80px] p-3 text-sm bg-white border border-gray-200 rounded-lg focus:outline-none focus:border-blue-400 resize-y mb-2"
          placeholder="e.g. CropWise — an app that helps small farmers sell crops at fair prices by tracking mandi rates. Voice: simple, trustworthy, empowering."
          value={bizBrief}
          onChange={e => setBizBrief(e.target.value)}
        />
        <Btn busy={busy === 'business'} disabled={!!busy || !hasTweets} onClick={genBusiness} idle="⚡ Generate Tweets for My Business" working="Writing..." />
        {!hasTweets && <span className="ml-3 text-[11px] text-gray-400">Fetch tweets above first</span>}
        {bizResult && <GeneratedTweets result={bizResult} showToast={showToast} />}
      </Step>

      {/* ── VIDEOS ── */}
      <SectionTitle className="mt-12">▶️ Video ideas</SectionTitle>

      {/* Step 1: fetch + transcribe */}
      <Step n={1} label="Fetch channels' last-24h videos (auto-transcribed)">
        <div className="flex gap-2 flex-wrap">
          <input
            className="flex-1 min-w-[240px] p-2.5 text-sm bg-white border border-gray-200 rounded-lg focus:outline-none focus:border-blue-400"
            placeholder="YouTube channels (name, @handle, or URL) — e.g. @mkbhd, @ColdFusion"
            value={channels}
            onChange={e => setChannels(e.target.value)}
          />
          <Btn busy={busy === 'videos'} disabled={!!busy} onClick={fetchVideos} idle="⚡ Fetch Videos" working="Fetching..." />
        </div>
        {videoFetch && <FetchedVideos result={videoFetch} />}
      </Step>

      {/* Step 2: generate ideas for business */}
      <Step n={2} label="Describe your business — the LLM uses the transcripts to write video ideas for you">
        <textarea
          className="w-full min-h-[80px] p-3 text-sm bg-white border border-gray-200 rounded-lg focus:outline-none focus:border-blue-400 resize-y mb-2"
          placeholder="e.g. CropWise — an app that helps farmers track mandi prices. Channel voice: practical, farmer-first, in Hindi + English."
          value={vidBrief}
          onChange={e => setVidBrief(e.target.value)}
        />
        <Btn busy={busy === 'videobiz'} disabled={!!busy || !hasVideos} onClick={genVideoIdeas} idle="⚡ Generate Video Ideas for My Business" working="Writing..." />
        {!hasVideos && <span className="ml-3 text-[11px] text-gray-400">Fetch videos above first</span>}
        {videoGen && <VideoResults result={videoGen} />}
      </Step>
    </div>
  );
}

// ── shared UI ──

function SectionTitle({ children, className = '' }) {
  return <div className={`text-lg font-bold text-gray-900 mb-4 ${className}`}>{children}</div>;
}

function Step({ n, label, children }) {
  return (
    <div className="mb-6">
      <div className="flex items-center gap-2 mb-2">
        <span className="w-5 h-5 rounded-full bg-blue-500 text-white text-[11px] font-bold flex items-center justify-center">{n}</span>
        <span className="text-[13px] font-semibold text-gray-700">{label}</span>
      </div>
      <div className="pl-7">{children}</div>
    </div>
  );
}

function Btn({ busy, disabled, onClick, idle, working }) {
  return (
    <button
      className={`px-4 py-2 text-sm font-semibold rounded transition-all inline-flex items-center gap-2 ${
        busy ? 'bg-gray-100 text-gray-400 cursor-wait' : disabled ? 'bg-gray-100 text-gray-300 cursor-not-allowed' : 'bg-blue-500 text-white hover:bg-blue-600 cursor-pointer'
      }`}
      onClick={onClick}
      disabled={disabled}
    >
      {busy && <span className="w-3.5 h-3.5 border-2 border-gray-300 border-t-blue-500 rounded-full animate-spin inline-block" />}
      {busy ? working : idle}
    </button>
  );
}

function SourceBar({ label, count, breakdown, prefix, emptyNote }) {
  return (
    <div className="flex items-center gap-2 text-[13px] text-gray-500 mt-4 mb-3 pb-2 border-b border-gray-200 flex-wrap">
      <span className="font-semibold text-gray-900">{label}</span>
      {breakdown && Object.keys(breakdown).length > 0 && <span className="text-gray-300">•</span>}
      {Object.entries(breakdown || {}).map(([k, c]) => (
        <span key={k} className="text-[11px] px-2 py-0.5 bg-blue-50 text-blue-600 rounded-full">{prefix}{k} ({c})</span>
      ))}
      {count === 0 && <span className="text-[11px] text-amber-600">{emptyNote}</span>}
    </div>
  );
}

function FetchedTweets({ result }) {
  const tweets = result.tweets || [];
  return (
    <div>
      <SourceBar
        label={`${result.count ?? tweets.length} tweets fetched`}
        count={result.count ?? tweets.length}
        breakdown={result.source_breakdown}
        prefix="@"
        emptyNote="no tweets found — account may be private, have no recent posts, or Twitter rate limit was hit"
      />
      <div className="grid gap-2">
        {tweets.map((t, i) => <FetchedTweetCard key={i} tweet={t} />)}
      </div>
    </div>
  );
}

function FetchedTweetCard({ tweet }) {
  const date = tweet.timestamp ? new Date(tweet.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : '';
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg p-3.5">
      <div className="flex items-start gap-3">
        <div className="text-lg shrink-0">🐦</div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-[13px] font-semibold text-gray-900">@{tweet.handle}</span>
            {date && <span className="text-[11px] text-gray-400">· {date}</span>}
          </div>
          <div className="text-sm text-gray-900 leading-relaxed whitespace-pre-wrap">{tweet.text}</div>
          <div className="flex items-center gap-4 mt-2 text-[11px] text-gray-400">
            <span>❤️ {fmtNum(tweet.likes)}</span>
            <span>🔁 {fmtNum(tweet.retweets)}</span>
            <span>💬 {fmtNum(tweet.replies)}</span>
            {tweet.url && <a href={tweet.url} target="_blank" rel="noopener noreferrer" className="ml-auto text-blue-500 hover:underline">Open ↗</a>}
          </div>
        </div>
      </div>
    </div>
  );
}

function GeneratedTweets({ result, showToast }) {
  const tweets = result.generated_tweets || [];
  return (
    <div>
      <div className="flex items-center gap-2 text-[13px] text-gray-500 mt-4 mb-3 pb-2 border-b border-gray-200">
        <span className="font-semibold text-gray-900">{tweets.length} tweets written for your business</span>
        <span className="text-gray-300">•</span>
        <span>based on {result.based_on_count} fetched tweets</span>
      </div>
      <div className="grid gap-2">
        {tweets.map((t, i) => <GenTweetCard key={i} tweet={t} showToast={showToast} />)}
      </div>
    </div>
  );
}

function GenTweetCard({ tweet, showToast }) {
  const text = tweet.tweet || '';
  const copy = () => navigator.clipboard.writeText(text).then(
    () => showToast('Copied!', 'success'), () => showToast('Copy failed', 'error'));
  return (
    <div className="bg-blue-50/40 border border-blue-100 rounded-lg p-4 hover:shadow-sm transition-shadow">
      <div className="flex items-start gap-3">
        <div className="text-lg shrink-0">✨</div>
        <div className="flex-1 min-w-0">
          <div className="text-sm text-gray-900 leading-relaxed whitespace-pre-wrap">{text}</div>
          <div className="flex items-center gap-2 mt-2.5 flex-wrap">
            {tweet.angle && <span className="text-[10px] px-2 py-0.5 bg-white border border-gray-200 text-gray-500 rounded-full">{tweet.angle}</span>}
            {tweet.inspired_by && <span className="text-[10px] text-gray-400 italic">↳ {tweet.inspired_by}</span>}
            <span className={`text-[10px] ml-auto ${text.length > 280 ? 'text-red-500 font-semibold' : 'text-gray-300'}`}>{text.length}/280</span>
          </div>
        </div>
        <button className="shrink-0 px-2.5 py-1 text-[11px] font-medium text-blue-600 bg-white border border-gray-200 rounded hover:bg-blue-50 cursor-pointer" onClick={copy}>Copy</button>
      </div>
    </div>
  );
}

function FetchedVideos({ result }) {
  const videos = result.videos || [];
  return (
    <div>
      <SourceBar
        label={`${result.count ?? videos.length} videos fetched (last 24h)`}
        count={result.count ?? videos.length}
        breakdown={result.source_breakdown}
        prefix=""
        emptyNote="no videos in the last 24h from these channels"
      />
      <div className="grid gap-2">
        {videos.map((v, i) => <FetchedVideoCard key={i} video={v} />)}
      </div>
    </div>
  );
}

function FetchedVideoCard({ video }) {
  const [open, setOpen] = useState(false);
  const t = video.transcript || '';
  const srcBadge = {
    captions: '📝 captions', whisper: '🎙️ whisper', none: 'no transcript', skipped: 'not transcribed', '': 'no transcript',
  }[video.transcript_source] || video.transcript_source;
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg p-3.5">
      <div className="flex items-start gap-3">
        <div className="text-lg shrink-0">▶️</div>
        <div className="flex-1 min-w-0">
          <div className="text-sm font-semibold text-gray-900 leading-snug">
            <a href={video.url} target="_blank" rel="noopener noreferrer" className="hover:text-blue-500">{video.title}</a>
          </div>
          <div className="flex items-center gap-3 mt-1 text-[11px] text-gray-400 flex-wrap">
            <span>{video.channel}</span>
            <span>👁 {fmtNum(video.views)}</span>
            <span className={`px-1.5 py-0.5 rounded ${t ? 'bg-green-50 text-green-600' : 'bg-gray-100 text-gray-400'}`}>{srcBadge}</span>
            {t && <button className="text-blue-500 hover:underline" onClick={() => setOpen(!open)}>{open ? 'hide transcript' : 'show transcript'}</button>}
          </div>
          {open && t && (
            <div className="mt-2 p-2.5 bg-white border border-gray-200 rounded text-[12px] text-gray-500 leading-relaxed max-h-52 overflow-y-auto whitespace-pre-wrap">{t}</div>
          )}
        </div>
      </div>
    </div>
  );
}

function VideoResults({ result }) {
  const videos = result.generated_videos || [];
  return (
    <div>
      <div className="flex items-center gap-2 text-[13px] text-gray-500 mt-4 mb-3 pb-2 border-b border-gray-200">
        <span className="font-semibold text-gray-900">{videos.length} video ideas for your business</span>
        <span className="text-gray-300">•</span>
        <span>based on {result.based_on_count} fetched videos</span>
      </div>
      <div className="grid gap-2">
        {videos.map((v, i) => <VideoCard key={i} idea={v} index={i} />)}
      </div>
    </div>
  );
}

function VideoCard({ idea, index }) {
  const [open, setOpen] = useState(false);
  const outline = idea.script_outline || [];
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg overflow-hidden hover:shadow-sm transition-shadow">
      <div className="flex items-center gap-3 px-4 py-3.5 cursor-pointer" onClick={() => setOpen(!open)}>
        <div className="text-xl w-8 text-center shrink-0">▶️</div>
        <div className="flex-1 min-w-0">
          <div className="text-[10px] text-gray-400 uppercase tracking-wide">Video idea {index + 1}</div>
          <div className="text-sm font-semibold text-gray-900 truncate">{idea.hook || idea.topic || ''}</div>
        </div>
        <div className={`text-xs text-gray-400 shrink-0 transition-transform ${open ? 'rotate-180' : ''}`}>▼</div>
      </div>
      {open && (
        <div className="px-4 pb-4 pl-16">
          <Field label="Title / Hook" value={idea.hook} bold />
          <Field label="Topic" value={idea.topic} />
          <Field label="Angle" value={idea.angle} />
          {idea.why_it_works && <Field label="Why it works" value={idea.why_it_works} muted />}
          {outline.length > 0 && (
            <div className="mb-3">
              <div className="text-[10px] font-semibold text-gray-400 uppercase tracking-wide mb-1">Script Outline</div>
              <div className="bg-white border border-gray-200 rounded-lg p-3 mt-1">
                {outline.map((step, j) => (
                  <div key={j} className="flex gap-2.5 py-1 text-xs text-gray-500">
                    <span className="font-bold text-blue-500 min-w-[18px]">{j + 1}.</span>
                    <span>{step}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Field({ label, value, bold, muted }) {
  if (!value) return null;
  const cls = bold ? 'text-sm font-semibold text-gray-900 leading-relaxed' : muted ? 'text-xs text-gray-400 italic leading-relaxed' : 'text-[13px] text-gray-500 leading-relaxed';
  return (
    <div className="mb-3">
      <div className="text-[10px] font-semibold text-gray-400 uppercase tracking-wide mb-1">{label}</div>
      <div className={cls}>{value}</div>
    </div>
  );
}
