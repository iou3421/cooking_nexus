import React,{useState} from 'react';
import {Plus,Heart,MessageCircle,Trash2,Send,ChefHat,UsersRound,Clock3,Eye,EyeOff,Edit3,Info,Bookmark,BookmarkCheck} from 'lucide-react';
import {api,isDemo} from '../api';
import {useAuth} from '../context/AuthContext';
import {useToast} from '../context/ToastContext';
import {getErrorMessage,parseTags} from '../lib/utils';
import {PageHead,Panel,Button,Modal,Field,EmptyState,Loading,ErrorState,Tag} from '../components/UI';
import {useResource} from '../lib/useResource';
import {Link} from 'react-router-dom';

const defaultForm={title:'',description:'',ingredients:'',instructions:'',prep_time_minutes:30,dietary_tags:''};
const postForm=(p)=>p?{title:p.title||'',description:p.description||'',ingredients:(p.ingredients||[]).map(i=>i.name||i).join(', '),instructions:(p.instructions||[]).join('\n'),prep_time_minutes:p.prep_time_minutes||30,dietary_tags:(p.dietary_tags||[]).join(', ')}:defaultForm;
function PostCard({
    post,
    onLike,
    onComment,
    onDeleteComment,
    onEdit,
    onDelete,
    onPublish,
    onFavorite,
    isFavorite,
    favoriteBusy,
    user
}){
 const [comment,setComment]=useState('');const [showComments,setShowComments]=useState(false);const isOwner=post.author_user_id===user?.id;
 const likes=post.like_count??post.like_user_ids?.length??0;
 async function submitComment(e){e.preventDefault();const value=comment.trim();if(!value)return;const ok=await onComment(post,value);if(ok)setComment('');setShowComments(true);}
 return <article className="post-card"><div className="post-header"><div className="small-avatar">{(post.author_name||'C').slice(0,1).toUpperCase()}</div><div><b>{post.author_name||'Community cook'}</b><small>{post.is_published?'Shared recipe':'Private draft'}</small></div>{isOwner&&<div className="post-author-actions"><button className="icon-button border" title="Edit" onClick={()=>onEdit(post)}><Edit3 size={16}/></button><button className="icon-button border destructive" title="Delete" onClick={()=>onDelete(post)}><Trash2 size={16}/></button></div>}</div>
 <div className="post-main"><div className="post-copy"><div className="tags"><Tag tone={post.is_published?'light':'cream'}>{post.is_published?'Community recipe':'Draft'}</Tag>{(post.dietary_tags||[]).slice(0,2).map(t=><Tag key={t}>{t}</Tag>)}</div><h3>
    <Link
        to={`/recipes/${encodeURIComponent(post.id)}`}
        style={{
            color: 'inherit',
            textDecoration: 'none'
        }}
    >
        {post.title}
    </Link>
</h3><p>{post.description||'Shared from the Cooking Nexus community.'}</p><div className="post-meta"><Clock3 size={15}/>{post.prep_time_minutes||'—'} min <span>·</span> {(post.ingredients||[]).length} ingredients</div></div><div className="post-image" style={{backgroundImage:post.image_url?`url(${post.image_url})`:undefined}}>{!post.image_url&&<ChefHat size={39}/>}</div></div>
 <div style={{padding: '0 20px 16px'}}>
    <Link
        className="btn btn-primary"
        to={`/recipes/${encodeURIComponent(post.id)}`}
    >
        View recipe & instructions
    </Link>
 </div>
 {isOwner && <div className="post-owner-banner"><span>{post.is_published?'This recipe is visible in the community.':'This draft is visible only to you.'}</span><button onClick={()=>onPublish(post)}>{post.is_published?<EyeOff size={16}/>:<Eye size={16}/>} {post.is_published?'Unpublish':'Publish now'}</button></div>}
 {post.is_published&&<><div className="post-interactions"><button className={post.liked_by_me?'liked':''} onClick={()=>onLike(post)}><Heart size={18} fill={post.liked_by_me?'currentColor':'none'}/> {likes} likes</button><button onClick={()=>setShowComments(v=>!v)}><MessageCircle size={18}/> {(post.comments||[]).length} comments</button>
 <button
    type="button"
    className={isFavorite ? 'liked' : ''}
    aria-pressed={isFavorite}
    disabled={favoriteBusy}
    onClick={() => onFavorite(post)}
 >
    {isFavorite ? (
        <BookmarkCheck size={18}/>
    ) : (
        <Bookmark size={18}/>
    )}

    {isFavorite ? 'Saved' : 'Save recipe'}
 </button></div>
 {showComments&&<div className="post-comments"><div className="comment-list">{(post.comments||[]).length?(post.comments||[]).map(c=><div key={c.id} className="comment"><div><b>{c.author_name||'Cook'}</b> {c.body}</div>{String(c.user_id)===String(user?.id)&&<button aria-label="Delete comment" onClick={()=>onDeleteComment(c)} className="icon-button destructive"><Trash2 size={15}/></button>}</div>):<p className="muted">No comments yet. Start the conversation!</p>}</div><form onSubmit={submitComment} className="comment-form"><input value={comment} onChange={e=>setComment(e.target.value)} maxLength={500} placeholder="Write a kind comment…" aria-label="Comment"/><Button type="submit" disabled={!comment.trim()}><Send size={17}/></Button></form></div>}
 </>}
 </article>;
}

export default function CommunityPage(){
 const {user}=useAuth();const {notify}=useToast();const [tab,setTab]=useState('feed');const [editor,setEditor]=useState(null);const [form,setForm]=useState(defaultForm);const [busy,setBusy]=useState(false);const [formError,setFormError]=useState('');const [mineWarning,setMineWarning]=useState('');
 const {data:feed,loading,error,reload}=useResource(()=>api.community.list(),[]);
 const {
    data: favorites,
    reload: reloadFavorites,
    loading: favoritesLoading,
    error: favoritesError
 } = useResource(
    () => api.favorites.list(),
    [user?.id]
 );

 const [favoriteBusy, setFavoriteBusy] = useState(false);
 const [mine,setMine]=useState([]);const [mineLoading,setMineLoading]=useState(false);
 async function reloadMine(){setMineLoading(true);setMineWarning('');try{setMine(await api.community.mine());}catch(e){setMineWarning('The backend needs GET /community/recipes/mine to display private drafts. See BACKEND_INTEGRATION.md.');}finally{setMineLoading(false);}}
 function changeTab(value){setTab(value);if(value==='mine')reloadMine();}
 function openEditor(post){setEditor(post||'new');setForm(postForm(post));setFormError('');}
 async function mutate(fn,success){try{await fn();notify(success);await reload();if(tab==='mine')await reloadMine();return true;}catch(e){notify(getErrorMessage(e),'error');return false;}}
 async function submit(e){e.preventDefault();if(!form.title.trim())return setFormError('Please enter a recipe title.');setBusy(true);setFormError('');const payload={title:form.title.trim(),description:form.description.trim(),ingredients:parseTags(form.ingredients).map(name=>({name})),instructions:form.instructions.split('\n').map(x=>x.trim()).filter(Boolean),prep_time_minutes:Number(form.prep_time_minutes)||30,dietary_tags:parseTags(form.dietary_tags)};
  try{if(editor==='new')await api.community.create(payload);else await api.community.update(editor.id,payload);setEditor(null);notify(editor==='new'?'Private draft created! Publish it in My recipes.':'Recipe updated.');if(tab==='mine')await reloadMine();else await reload();}catch(err){setFormError(getErrorMessage(err));}finally{setBusy(false);}}
 function isFavorite(recipeId) {
    return (favorites || []).some(
        f => String(f.id) === String(recipeId)
    );
 }
 async function toggleFavorite(post) {
    if (favoriteBusy || favoritesLoading || favoritesError) {
        return;
    }

    const alreadySaved = isFavorite(post.id);

    setFavoriteBusy(true);

    try {
        if (alreadySaved) {
            await api.favorites.remove(post.id);
        } else {
            await api.favorites.add(post.id);
        }

        const updatedFavorites = await reloadFavorites();

        if (updatedFavorites === null) {
            notify(
                'Favorite updated, but the list could not refresh.',
                'error'
            );
            return;
        }

        notify(
            alreadySaved
                ? 'Recipe removed from favorites.'
                : 'Recipe saved to favorites.'
        );

    } catch (e) {
        notify(getErrorMessage(e), 'error');
    } finally {
        setFavoriteBusy(false);
    }
 }
 const handlers={onLike:p=>mutate(()=>p.liked_by_me?api.community.unlike(p.id):api.community.like(p.id),p.liked_by_me?'Like removed.':'Recipe liked.'),onComment:(p,body)=>mutate(()=>api.community.comment(p.id,body),'Comment posted.'),onDeleteComment:c=>mutate(()=>api.community.deleteComment(c.id),'Comment deleted.'),onEdit:openEditor,onDelete:p=>{if(confirm(`Delete "${p.title}"?`))mutate(()=>api.community.remove(p.id),'Recipe deleted.');},onPublish:p=>mutate(()=>api.community.publish(p.id,!p.is_published),p.is_published?'Recipe is now private.':'Recipe published!')};
 const list=tab==='feed'?feed:mine;
 return <><PageHead eyebrow="THE COOKING COMMUNITY" title="Community recipes" subtitle="Share your creations, discover new ideas, and cook together." action={<Button onClick={()=>openEditor(null)}><Plus size={18}/> Share a recipe</Button>}/>
 <div className="community-layout"><main><div className="tab-strip"><button className={tab==='feed'?'active':''} onClick={()=>changeTab('feed')}><UsersRound size={18}/> Community feed</button><button className={tab==='mine'?'active':''} onClick={()=>changeTab('mine')}><ChefHat size={18}/> My recipes & drafts</button></div>
 {mineWarning&&tab==='mine'&&<div className="info-note"><Info size={18}/>{mineWarning}</div>}
 {favoritesError && (
    <div className="info-note">
        <Info size={18}/>
        Could not load your saved recipes.
        <Button
            variant="outline"
            onClick={reloadFavorites}
        >
            Retry
        </Button>
    </div>
 )}
 {(tab==='feed'?loading:mineLoading)?<Loading/>:error&&tab==='feed'?<ErrorState message={error} onRetry={reload}/>:list?.length?<div className="feed-list">{list.map(p=><PostCard
    key={p.id}
    post={p}
    user={user}
    {...handlers}
    isFavorite={isFavorite(p.id)}
    onFavorite={toggleFavorite}
    favoriteBusy={
        favoriteBusy ||
        favoritesLoading ||
        Boolean(favoritesError)
    }
/>)}</div>:<EmptyState icon={UsersRound} title={tab==='mine'?'No recipes of your own yet':'No community recipes yet'} description="Create a recipe draft, then publish it when you're ready to share." action={<Button onClick={()=>openEditor(null)}><Plus size={17}/> Create a recipe</Button>}/>}
 </main><aside className="community-aside"><Panel className="welcome-community"><div className="welcome-symbol"><UsersRound size={27}/></div><h3>Cook together</h3><p>Cooking Nexus brings simple recipe sharing to your kitchen. Post what worked, like creations, and exchange ideas.</p><Button variant="outline" onClick={()=>openEditor(null)}>Write a recipe</Button></Panel><Panel className="guidelines"><h3>Keep the kitchen welcoming</h3><p>Share original recipes and helpful comments. Avoid posting personal information or unsafe food advice.</p></Panel>{isDemo&&<Panel className="demo-context"><h3>Prototype note</h3><p>Posts and comments are stored only in this browser. The real backend must enforce author/comment ownership and authentication.</p></Panel>}</aside></div>
 {editor&&<Modal title={editor==='new'?'Create a recipe draft':`Edit ${editor.title}`} onClose={()=>setEditor(null)} wide><form onSubmit={submit} className="modal-body form-stack"><Field label="Recipe title"><input required maxLength={120} value={form.title} onChange={e=>setForm({...form,title:e.target.value})} placeholder="e.g. Roasted garlic potatoes"/></Field><Field label="Description"><textarea rows={3} maxLength={700} value={form.description} onChange={e=>setForm({...form,description:e.target.value})} placeholder="What's special about this recipe?"/></Field><Field label="Ingredients" hint="Separate each ingredient with a comma."><input value={form.ingredients} onChange={e=>setForm({...form,ingredients:e.target.value})} placeholder="Potatoes, Garlic, Olive oil, Salt"/></Field><Field label="Instructions" hint="Put each step on its own line."><textarea rows={5} value={form.instructions} onChange={e=>setForm({...form,instructions:e.target.value})} placeholder={'Chop potatoes\nSeason them\nRoast until golden'}/></Field><div className="form-row"><Field label="Preparation time (minutes)"><input type="number" min="1" max="999" value={form.prep_time_minutes} onChange={e=>setForm({...form,prep_time_minutes:e.target.value})}/></Field><Field label="Dietary tags (optional)" hint="Only select tags you can support with ingredient information."><input value={form.dietary_tags} onChange={e=>setForm({...form,dietary_tags:e.target.value})} placeholder="Vegetarian, Dairy-free"/></Field></div><div className="info-note"><Info size={17}/> Recipes are created as private drafts. Publish them from My recipes & drafts after reviewing.</div>{formError&&<div className="form-alert" role="alert">{formError}</div>}<div className="modal-actions"><Button variant="outline" onClick={()=>setEditor(null)}>Cancel</Button><Button type="submit" disabled={busy}>{busy?'Saving…':'Save draft'}</Button></div></form></Modal>}
 </>;
}
