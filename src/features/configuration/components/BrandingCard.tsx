import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, ImageUp, X } from 'lucide-react';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { useToast } from '@/components/feedback/ToastContext';
import { validateLogoFile } from '@/lib/validation';
import { brandingService } from '@/services';

/** Logo of the signed-in company (Admin) or sub company (HR): picked, checked, then saved through the API. */
export function BrandingCard() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState('');

  const { data: branding } = useQuery({ queryKey: ['branding'], queryFn: () => brandingService.get() });
  const preview = branding?.logoUrl ?? null;
  // The stored file can be gone (another server's disk, a redeploy): show the default mark, not a broken image.
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null);
  const showImage = preview !== null && preview !== brokenUrl;

  const upload = useMutation({
    mutationFn: (file: File) => brandingService.upload(file),
    onSuccess: (saved) => {
      queryClient.setQueryData(['branding'], saved);
      toast.success('Logo saved', 'The new logo is in place');
    },
    onError: (e: Error) => setError(e.message),
  });
  const remove = useMutation({
    mutationFn: () => brandingService.remove(),
    onSuccess: (saved) => {
      queryClient.setQueryData(['branding'], saved);
      toast.success('Logo removed', 'The default logo is shown again');
    },
    onError: (e: Error) => setError(e.message),
  });

  function onFileChosen(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ''; // allow choosing the same file again after fixing an error
    if (!file) return;
    const problem = validateLogoFile(file);
    if (problem) {
      setError(problem);
      return;
    }
    setError('');
    upload.mutate(file);
  }

  return (
    <Card>
      <CardHeader title="Branding" subtitle="Upload company logo" />
      <CardBody>
        <div className="border-2 border-dashed border-surface-200 rounded-xl p-8 text-center">
          {showImage ? (
            <img src={preview} alt="Selected logo preview" onError={() => setBrokenUrl(preview)} className="mx-auto mb-3 h-16 w-16 rounded-2xl object-contain ring-1 ring-surface-200" />
          ) : (
            <div className="h-16 w-16 bg-brand-600 rounded-2xl flex items-center justify-center mx-auto mb-3">
              <Building2 className="h-8 w-8 text-white" />
            </div>
          )}
          <p className="text-sm font-medium text-surface-700">Company Logo</p>
          <p className="text-xs text-surface-400 mt-1">PNG or JPG, up to 2 MB</p>

          <input ref={inputRef} type="file" accept="image/png,image/jpeg" className="hidden" onChange={onFileChosen} aria-label="Choose logo file" />
          <div className="mt-3 flex items-center justify-center gap-2">
            <Button variant="outline" size="sm" leftIcon={<ImageUp className="h-4 w-4" />} loading={upload.isPending} onClick={() => inputRef.current?.click()}>
              {preview ? 'Choose another' : 'Upload Logo'}
            </Button>
            {preview && (
              <Button variant="ghost" size="sm" leftIcon={<X className="h-4 w-4" />} loading={remove.isPending} onClick={() => { setError(''); remove.mutate(); }}>
                Remove
              </Button>
            )}
          </div>
          {error && <p className="form-error mt-3" role="alert">{error}</p>}
        </div>
      </CardBody>
    </Card>
  );
}
