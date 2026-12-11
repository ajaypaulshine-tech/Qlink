import { Link } from 'react-router-dom';
import { Lock } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { homePathForRole } from '@/config/navigation';

/** Shown in place of a page whose feature the company does not have (e.g. an old bookmark). */
export function FeatureDisabled({ name }: { name: string }) {
  const { user } = useAuthStore();
  return (
    <div className="page-container">
      <div className="mx-auto mt-16 max-w-md text-center" role="alert">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-warning-50 text-warning-600">
          <Lock className="h-6 w-6" />
        </div>
        <h1 className="mt-5 text-xl font-semibold text-surface-900">You don't have access to {name}</h1>
        <p className="mt-2 text-sm text-surface-500">
          {name} is not enabled for your organisation. If you need it, please contact your administrator.
        </p>
        {user && (
          <Link to={homePathForRole(user.role)} className="mt-6 inline-block text-sm font-medium text-brand-600 hover:underline">
            Go to home
          </Link>
        )}
      </div>
    </div>
  );
}
