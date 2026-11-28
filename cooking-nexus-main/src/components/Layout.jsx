import React, { useEffect, useState } from 'react';
import {
  NavLink,
  Outlet,
  useNavigate,
  Link,
} from 'react-router-dom';

import {
  LayoutDashboard,
  Heart,
  Refrigerator,
  ShoppingBasket,
  UsersRound,
  UserRound,
  LogOut,
  Menu,
  X,
  Search,
  Leaf,
  ChefHat,
  Bell,
} from 'lucide-react';

import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { api, isDemo } from '../api';


const nav = [
  ['/', LayoutDashboard, 'Dashboard'],
  ['/pantry', Refrigerator, 'Pantry'],
  ['/discover', Search, 'Discover'],
  ['/favorites', Heart, 'Favorites'],
  ['/shopping', ShoppingBasket, 'Shopping List'],
  ['/community', UsersRound, 'Community'],
  ['/profile', UserRound, 'Profile'],
];


export function Brand() {
  return (
    <div className="brand">
      <span className="brand-symbol">
        <ChefHat size={21} />
        <Leaf size={13} />
      </span>

      <span>
        <b>
          Cooking
          <br />
          Nexus
        </b>

        <small>
          Good food. Less waste.
        </small>
      </span>
    </div>
  );
}


export default function Layout() {

  const { user, logout } = useAuth();
  const { notify } = useToast();

  const navigate = useNavigate();

  const [menu, setMenu] = useState(false);

  const [
    sidebarCollapsed,
    setSidebarCollapsed,
  ] = useState(false);

  const [search, setSearch] = useState('');

  const [
    notifications,
    setNotifications,
  ] = useState([]);

  const [
    notificationOpen,
    setNotificationOpen,
  ] = useState(false);


  /*
   * Load notifications immediately
   * and refresh every 15 seconds.
   */
  useEffect(() => {

    if (!user || isDemo) {
      return;
    }

    let active = true;


    async function loadNotifications() {

      try {

        const data =
          await api.notifications.list();


        if (active) {
          setNotifications(data);
        }

      } catch (error) {

        if (error?.status !== 401) {
          console.error(
            'Failed to load notifications:',
            error
          );
        }
      }
    }


    loadNotifications();


    const timer = setInterval(
      loadNotifications,
      15000
    );


    return () => {
      active = false;
      clearInterval(timer);
    };

  }, [user?.id]);


  const unreadCount =
    notifications.filter(
      notification =>
        !notification.is_read
    ).length;


  async function toggleNotifications() {

    const opening =
      !notificationOpen;


    setNotificationOpen(opening);


    /*
     * Opening the notification menu
     * marks existing notifications as read.
     */
    if (
      opening &&
      unreadCount > 0 &&
      !isDemo
    ) {

      setNotifications(items =>
        items.map(notification => ({
          ...notification,
          is_read: true,
        }))
      );


      try {

        await api.notifications.markAllRead();

      } catch (error) {

        notify(
          error?.message ||
            'Could not mark notifications as read.',
          'error'
        );
      }
    }
  }


  function openNotification(notification) {

    setNotificationOpen(false);

    if (
      notification?.recipe?.id
    ) {

      navigate(
        `/recipes/${notification.recipe.id}`
      );
    }
  }


  async function handleLogout() {

    try {

      await logout();

      navigate('/login');

    } catch (error) {

      notify(
        error?.message ||
          'Could not sign out.',
        'error'
      );
    }
  }


  function doSearch(event) {

    event.preventDefault();

    const query =
      search.trim();


    if (!query) {
      return;
    }


    navigate(
      `/discover?q=${encodeURIComponent(
        query
      )}`
    );

    setSearch('');
  }


  return (

    <div
      className={`app-layout ${
        sidebarCollapsed
          ? 'sidebar-collapsed'
          : ''
      }`}
    >

      {menu && (

        <div
          className="mobile-backdrop"
          onClick={() =>
            setMenu(false)
          }
        />

      )}


      <aside
        className={`sidebar ${
          menu
            ? 'sidebar-show'
            : ''
        }`}
      >

        <div className="sidebar-top">

          <Brand />

          <button
            className="mobile-close icon-button"
            onClick={() =>
              setMenu(false)
            }
            aria-label="Close menu"
          >
            <X size={21} />
          </button>

        </div>


        <nav className="side-nav">

          {nav.map(
            ([to, Icon, label]) => (

              <NavLink
                key={to}
                end={to === '/'}
                to={to}
                className={
                  ({ isActive }) =>
                    `side-link ${
                      isActive
                        ? 'active'
                        : ''
                    }`
                }
                onClick={() =>
                  setMenu(false)
                }
              >

                <Icon size={19} />

                <span>
                  {label}
                </span>

              </NavLink>

            )
          )}

        </nav>


        <div className="sidebar-footer">

          <div className="sidebar-inspiration">

            <div>
              🍅 🥬 🥕
            </div>

            <p>
              Turn your ingredients
              into amazing meals.
            </p>

          </div>


          <button
            onClick={handleLogout}
            className="side-link logout"
          >

            <LogOut size={18} />

            Sign out

          </button>

        </div>

      </aside>


      <div className="app-main">

        <header className="app-topbar">

          <button
            className="icon-button mobile-menu"
            onClick={() =>
              setMenu(true)
            }
            aria-label="Open menu"
          >
            <Menu />
          </button>


          <button
            className="icon-button desktop-menu"
            onClick={() =>
              setSidebarCollapsed(
                previous =>
                  !previous
              )
            }
            aria-label="Toggle sidebar"
          >
            <Menu />
          </button>


          <form
            className="top-search"
            onSubmit={doSearch}
          >

            <Search size={18} />

            <input
              aria-label="Search recipes"
              placeholder="Search recipes or ingredients..."
              value={search}
              onChange={event =>
                setSearch(
                  event.target.value
                )
              }
            />

            <kbd>
              ↵
            </kbd>

          </form>


          <div className="topbar-right">

            {isDemo && (

              <span className="demo-pill">
                DEMO MODE
              </span>

            )}


            {!isDemo && (

              <div className="notification-wrap">

                <button
                  className="icon-button notification-button"
                  onClick={
                    toggleNotifications
                  }
                  aria-label="Notifications"
                >

                  <Bell size={20} />


                  {unreadCount > 0 && (

                    <span className="notification-badge">

                      {unreadCount > 99
                        ? '99+'
                        : unreadCount}

                    </span>

                  )}

                </button>


                {notificationOpen && (

                  <div className="notification-panel panel">

                    <div className="notification-panel-head">

                      <b>
                        Notifications
                      </b>

                      <span>

                        {notifications.length
                          ? `${notifications.length} recent`
                          : 'No notifications'}

                      </span>

                    </div>


                    {notifications.length === 0 ? (

                      <div className="notification-empty">

                        No likes or comments yet.

                      </div>

                    ) : (

                      notifications.map(
                        notification => (

                          <button
                            key={
                              notification.id
                            }
                            className={
                              `notification-item ${
                                notification.is_read
                                  ? ''
                                  : 'unread'
                              }`
                            }
                            onClick={() =>
                              openNotification(
                                notification
                              )
                            }
                          >

                            <span>

                              <b>
                                {
                                  notification
                                    .actor
                                    ?.display_name
                                }
                              </b>


                              {notification.type ===
                              'like'
                                ? ' liked your recipe '
                                : ' commented on your recipe '
                              }


                              <strong>
                                {
                                  notification
                                    .recipe
                                    ?.title
                                }
                              </strong>

                            </span>


                            <small>

                              {new Date(
                                notification.created_at
                              ).toLocaleString()}

                            </small>

                          </button>

                        )
                      )

                    )}

                  </div>

                )}

              </div>

            )}


            <div
              className="user-avatar"
              title={
                user?.display_name
              }
            >

              {(user?.display_name || 'U')
                .slice(0, 1)
                .toUpperCase()}

            </div>

          </div>

        </header>


        {isDemo && (

          <div className="demo-notice">

            <b>
              Frontend preview:
            </b>

            {' '}
            Data is stored in this
            browser only; login is
            simulated, and cookbook
            search/LLM are placeholders.

            {' '}

            <Link to="/profile">
              About demo mode
            </Link>

          </div>

        )}


        <div className="page-container">

          <Outlet />

        </div>


        <footer className="site-footer">

          Cooking Nexus ·
          Team Nexus · CSI 2999

          <span>
            Made for thoughtful cooking
            and less food waste.
          </span>

        </footer>

      </div>

    </div>
  );
}