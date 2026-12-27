import { Link } from 'react-router-dom';
import { Printer } from 'lucide-react';
import { buttonClass } from '@/components/ui/buttonStyles';

/**
 * Opens a document's print page in the same tab; the print page has a Back button. Not a new tab: Safari's
 * pop-up blocker stops both window.open and target="_blank" links, so Print did nothing there.
 */
export function PrintLink({ path, children = 'Print', className }: { path: string; children?: React.ReactNode; className?: string }) {
  return (
    <Link to={path} className={buttonClass('outline', 'sm', className)}>
      <span className="flex-shrink-0"><Printer className="h-4 w-4" /></span>
      {children}
    </Link>
  );
}
