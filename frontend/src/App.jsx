import { useState } from 'react';
import Topbar from './components/Topbar';
import ContentGenerator from './components/ContentGenerator';
import Toast from './components/Toast';

export default function App() {
  const [toast, setToast] = useState(null);

  const showToast = (msg, type) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 4000);
  };

  return (
    <div className="max-w-[1100px] mx-auto px-6 pb-16">
      <Topbar />
      <ContentGenerator showToast={showToast} />
      {toast && <Toast msg={toast.msg} type={toast.type} />}
    </div>
  );
}
