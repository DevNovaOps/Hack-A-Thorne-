import Navbar from '../components/Navbar/Navbar';
import Footer from '../components/Footer/Footer';
import './PublicLayout.css';

export default function PublicLayout({ children }) {
  return (
    <div className="vs-public-layout">
      <Navbar />
      <main className="vs-public-layout__main">{children}</main>
      <Footer />
    </div>
  );
}
