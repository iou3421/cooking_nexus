import React, {useEffect, useState} from 'react';
import {Plus, Search, Pencil, Trash2, Minus, ArrowRight, Info, Refrigerator, Filter, ImagePlus, ImageOff, Upload, Check} from 'lucide-react';
import {api, isDemo} from '../api';
import {useResource} from '../lib/useResource';
import {useToast} from '../context/ToastContext';
import {expiryInfo, humanDate, getErrorMessage} from '../lib/utils';
import {pantryArtwork, pantryIcon} from '../lib/pantryCatalog';
import {PageHead, Panel, Status, Field, Modal, Button, EmptyState, Loading, ErrorState} from '../components/UI';

const blank = {name:'', quantity:'1', unit:'', expiration_date:''};
const types = ['image/jpeg', 'image/png', 'image/webp'];
const maxBytes = 2 * 1024 * 1024;

function LibraryPicture({imageKey}) {
  const src = pantryArtwork[imageKey];
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  return src && !failed
    ? <img src={src} alt="" onError={() => setFailed(true)}/>
    : <span className="pantry-glyph" aria-hidden="true">{pantryIcon(imageKey)}</span>;
}

// A private photo is fetched with the authenticated API and never put into
// localStorage or a public URL. Object URLs are revoked on unmount/replacement.
function PantryPicture({item}) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    setUrl('');
    if (!item?.has_custom_photo) return;
    const controller = new AbortController();
    let active = true, objectUrl = '';
    api.pantry.getPhoto(item.id, controller.signal).then(blob => {
      if (!active) return;
      objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
    }).catch(() => { if (active) setUrl(''); });
    return () => {active = false; controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl);};
  }, [item?.id, item?.has_custom_photo]);
  if (url && item?.has_custom_photo) return <img src={url} alt={`${item.name} photo`}/>;
  if (item?.image_key) return <LibraryPicture imageKey={item.image_key}/>;
  return <span className="pantry-glyph" aria-hidden="true">🥬</span>;
}

function FilePreview({file}) {
  const [url,setUrl] = useState('');
  useEffect(() => {
    if (!file) {setUrl('');return;}
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);
  return url ? <img src={url} alt="Selected photo preview"/> : <ImagePlus size={32}/>;
}

export default function PantryPage() {
  const {notify} = useToast();
  const {data:pantry, loading, error, reload} = useResource(() => api.pantry.list(), []);
  const {data:catalog, loading:catalogLoading, error:catalogError, reload:reloadCatalog} = useResource(() => api.pantry.imageLibrary(), []);
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState(blank);
  const [term, setTerm] = useState('');
  const [filter, setFilter] = useState('all');
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState('');
  const [photoMode,setPhotoMode] = useState('none');
  const [libraryKey,setLibraryKey] = useState('');
  const [librarySearch,setLibrarySearch] = useState('');
  const [category,setCategory] = useState('all');
  const [file,setFile] = useState(null);
  const [photoSavedItem,setPhotoSavedItem] = useState(null);

  function edit(item) {
    setForm(item ? {name:item.name,quantity:String(item.quantity),unit:item.unit||'',expiration_date:item.expiration_date||''} : {...blank});
    setModal(item || 'new');
    setPhotoMode(item ? 'keep' : 'none');
    setLibraryKey(item?.image_key || '');
    setFile(null); setLibrarySearch(''); setCategory('all'); setFormError(''); setPhotoSavedItem(null);
  }
  function close() { if (!busy) {setModal(null);setFile(null);} }
  function choose(entry) {
    setLibraryKey(entry.key);setPhotoMode('library');setFormError('');
    if (modal === 'new' || !form.name.trim()) setForm(previous => ({...previous,name:entry.name}));
  }
  function chooseFile(event) {
    const selected = event.target.files?.[0];
    if (!selected) return;
    if (!types.includes(selected.type) || selected.size > maxBytes || selected.size === 0) {
      event.target.value='';setFile(null);setFormError('Choose a nonempty JPEG, PNG or WebP photo up to 2 MiB.');return;
    }
    setFile(selected);setPhotoMode('upload');setFormError('');
  }
  async function submit(event) {
    event.preventDefault();setFormError('');
    const q = Number(form.quantity);
    if (!form.name.trim()) return setFormError('Name is required.');
    if (!Number.isFinite(q) || q <= 0) return setFormError('Quantity must be greater than zero.');
    if (photoMode === 'library' && !libraryKey) return setFormError('Select an image from the library.');
    if (photoMode === 'upload' && !file) return setFormError('Choose a photo to upload.');
    setBusy(true);
    let saved = photoSavedItem;
    try {
      const values = {name:form.name.trim(),quantity:q,unit:form.unit.trim(),expiration_date:form.expiration_date||null};
      saved = modal === 'new' && !saved ? await api.pantry.create(values) : await api.pantry.update(saved?.id ?? modal.id,values);
      // Persist the created ID before the separate image request. If the image
      // fails, retries update this item rather than creating another one.
      setPhotoSavedItem(saved);
      if (photoMode === 'library') await api.pantry.selectPhoto(saved.id,libraryKey);
      else if (photoMode === 'upload') await api.pantry.uploadPhoto(saved.id,file);
      else if (photoMode === 'none' && (saved.image_key || saved.has_custom_photo)) await api.pantry.removePhoto(saved.id);
      setModal(null);setFile(null);setPhotoSavedItem(null);notify('Pantry updated.');await reload();
    } catch (e) {
      setFormError(saved ? `Item saved, but the remaining change failed: ${getErrorMessage(e)} Retry, choose No photo, or close to keep the saved item.` : getErrorMessage(e));
      if (saved) await reload();
    } finally {setBusy(false);}
  }
  async function remove(item) {
    if (!confirm(`Delete ${item.name} from your pantry?`)) return;
    try {await api.pantry.remove(item.id);notify('Pantry item removed.');reload();}catch(e){notify(getErrorMessage(e),'error');}
  }
  async function useItem(item) {
    const answer = prompt(`How much ${item.name} would you like to use?`,'1');
    if (answer === null) return;
    const n = Number(answer);
    if (!Number.isFinite(n) || n <= 0) return notify('Enter a positive quantity.','error');
    if (n > Number(item.quantity)) return notify('You cannot use more than the available quantity.','error');
    try {
      const newQty = Number(item.quantity)-n;
      if (newQty === 0) {if (!confirm('Quantity will reach zero. Remove this item?')) return;await api.pantry.remove(item.id);}
      else await api.pantry.update(item.id,{quantity:newQty});
      notify('Quantity updated.');reload();
    } catch(e){notify(getErrorMessage(e),'error');}
  }
  const rows = (pantry||[]).filter(p => p.name.toLowerCase().includes(term.trim().toLowerCase()) && (filter === 'all' || expiryInfo(p.expiration_date).label === filter));
  const categories = [...new Set((catalog||[]).map(entry=>entry.category))];
  const entries = (catalog||[]).filter(entry => (category === 'all' || entry.category === category) && entry.name.toLowerCase().includes(librarySearch.trim().toLowerCase()));
  const existing = photoSavedItem || (modal !== 'new' ? modal : null);

  return <>
    <PageHead eyebrow="MANAGE INGREDIENTS" title="My Pantry" subtitle="Keep track of what you have and what needs using." action={<Button onClick={()=>edit(null)}><Plus size={17}/> Add item</Button>}/>
    <Panel>
      <div className="toolbar">
        <div className="search-input"><Search size={18}/><input placeholder="Search pantry items…" aria-label="Search pantry items" value={term} onChange={e=>setTerm(e.target.value)}/></div>
        <div className="select-with-icon"><Filter size={17}/><select aria-label="Filter items by expiration status" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All items</option><option value="Not tracked">Not tracked</option><option value="Expiring soon">Expiring soon</option><option value="Expired">Expired</option><option value="Normal">Normal</option></select></div>
      </div>
      {loading ? <Loading/> : error ? <ErrorState message={error} onRetry={reload}/> : rows.length ?
        <ul className="pantry-item-list" aria-label="Pantry items">{rows.map(item=><li className="pantry-item-row" key={item.id}>
          <div className="pantry-item-thumbnail"><PantryPicture item={item}/></div>
          <div className="pantry-item-details">
            <h3>{item.name}</h3>
            <p className="pantry-quantity">{item.quantity} <span className="muted">{item.unit}</span></p>
          </div>
          <div className="pantry-item-status">
            <Status date={item.expiration_date}/>
            <p className="pantry-expiry">{item.expiration_date?`Expiration: ${humanDate(item.expiration_date)}`:'No expiration date added'}</p>
          </div>
          <div className="pantry-item-actions"><Button variant="outline" onClick={()=>useItem(item)}><Minus size={14}/> Use</Button><button className="icon-button border" title={`Edit ${item.name}`} aria-label={`Edit ${item.name}`} onClick={()=>edit(item)}><Pencil size={16}/></button><button className="icon-button border destructive" aria-label={`Delete ${item.name}`} onClick={()=>remove(item)}><Trash2 size={16}/></button></div>
        </li>)}</ul> : <EmptyState icon={Refrigerator} title="No matching pantry items" description="Try a different filter or add your first item." action={<Button onClick={()=>edit(null)}><Plus size={17}/> Add an item</Button>}/>}
      <div className="info-note"><Info size={18}/><div><b>Expiration dates are optional.</b> Cooking Nexus only tracks dates you manually enter. Photos are for identification, not automatic recognition or food-safety checks.</div></div>
    </Panel>
    {modal && <Modal wide title={modal==='new'?'Add pantry item':`Edit ${modal.name}`} onClose={close}>
      <form onSubmit={submit} className="modal-body form-stack pantry-editor">
        <fieldset disabled={busy} className="pantry-fieldset">
          <div className="pantry-editor-top">
            <div className="pantry-preview">
              {photoMode==='upload' ? <FilePreview file={file}/> : photoMode==='library' && libraryKey ? <LibraryPicture imageKey={libraryKey}/> : photoMode==='keep' ? <PantryPicture item={existing}/> : <ImagePlus size={32}/>}
            </div>
            <Field label="Item name"><input required maxLength={100} placeholder="e.g. Tomatoes" value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/></Field>
          </div>
          <div className="pantry-photo-tabs" role="group" aria-label="Photo source">
            {existing && <Button variant="outline" aria-pressed={photoMode==='keep'} onClick={()=>setPhotoMode('keep')}>Keep current</Button>}
            <Button variant="outline" aria-pressed={photoMode==='library'} onClick={()=>setPhotoMode('library')}><ImagePlus size={16}/> Library</Button>
            {!isDemo && <Button variant="outline" aria-pressed={photoMode==='upload'} onClick={()=>setPhotoMode('upload')}><Upload size={16}/> My photo</Button>}
            <Button variant="outline" aria-pressed={photoMode==='none'} onClick={()=>setPhotoMode('none')}><ImageOff size={16}/> No photo</Button>
          </div>
          {photoMode==='library' && <section className="pantry-library" aria-label="Ingredient image library">
            <div className="pantry-library-filters"><input aria-label="Search ingredient library" placeholder="Search ingredients…" value={librarySearch} onChange={e=>setLibrarySearch(e.target.value)}/><select aria-label="Ingredient category" value={category} onChange={e=>setCategory(e.target.value)}><option value="all">All categories</option>{categories.map(c=><option key={c}>{c}</option>)}</select></div>
            {catalogLoading?<Loading/>:catalogError?<ErrorState message={catalogError} onRetry={reloadCatalog}/>:entries.length?<div className="pantry-library-grid">{entries.map(entry=><button type="button" className="pantry-library-tile" aria-pressed={libraryKey===entry.key} key={entry.key} onClick={()=>choose(entry)}><div className="pantry-library-image"><LibraryPicture imageKey={entry.key}/></div><span>{entry.name}</span>{libraryKey===entry.key&&<Check className="pantry-library-check" size={15}/>}</button>)}</div>:<p className="muted">No matching ingredients. Try a different search.</p>}
            <small>Library illustrations are shared. You can edit the ingredient name after selecting one.</small>
          </section>}
          {photoMode==='upload' && <div className="pantry-upload"><Field label="Choose your private photo" hint="JPEG, PNG or WebP, up to 2 MiB. The server compresses and removes image metadata."><input type="file" accept="image/jpeg,image/png,image/webp" onChange={chooseFile}/></Field>{file&&<small>{file.name}</small>}</div>}
          {isDemo && <small className="muted">Personal uploads are available in connected API mode, not the local mock demo.</small>}
          <div className="form-row"><Field label="Quantity"><input required type="number" min="0.01" step="any" value={form.quantity} onChange={e=>setForm({...form,quantity:e.target.value})}/></Field><Field label="Unit (optional)"><input list="pantry-units" placeholder="e.g. lb, cups" maxLength={20} value={form.unit} onChange={e=>setForm({...form,unit:e.target.value})}/><datalist id="pantry-units">{['pieces','g','kg','lb','oz','ml','L','cups','packages','tsp','tbsp'].map(u=><option value={u} key={u}/>)}</datalist></Field></div>
          <Field label="Expiration date (optional)" hint="Leave blank to show Not tracked. We never guess this date."><input type="date" value={form.expiration_date} onChange={e=>setForm({...form,expiration_date:e.target.value})}/></Field>
        </fieldset>
        {formError&&<div className="form-alert" role="alert">{formError}</div>}
        <div className="modal-actions"><Button disabled={busy} variant="outline" onClick={close}>{photoSavedItem?'Close':'Cancel'}</Button><Button disabled={busy} type="submit">{busy?'Saving…':'Save item'}<ArrowRight size={16}/></Button></div>
      </form>
    </Modal>}
  </>;
}
