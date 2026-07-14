export default function Topbar() {
  return (
    <div className="flex items-center justify-between py-5 border-b border-gray-200 sticky top-0 bg-white z-50">
      <div className="text-lg font-bold text-gray-900">
        Content<span className="text-blue-500">Gen</span>
      </div>
      <div className="text-xs text-gray-400">Handle-driven tweet & video idea generator</div>
    </div>
  );
}
