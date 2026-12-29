/* core.js : data, languages, map drawing, shortest path and price. No page code here. */
(function () {
  'use strict';
  const W = (window.W = {});
  const MAP = window.WASEL_MAP;
  const NS = 'http://www.w3.org/2000/svg';

  /* ---------------------------------------------------------------- helpers */
  W.$ = (sel, root = document) => root.querySelector(sel);
  W.$$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  W.esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  W.svgEl = (name, attrs = {}) => {
    const e = document.createElementNS(NS, name);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  };
  W.rand4 = () => String(Math.floor(1000 + Math.random() * 9000));
  W.money = (n) => (Math.round(n * 10) / 10).toString();

  /* ---------------------------------------------------------------- languages */
  const STR = {
    en: {
      nav_home: 'Home', nav_products: 'Products',
      prod_title: 'Products', prod_browse: 'Browse products', prod_sell: 'Sell a product', prod_none: 'No products yet. Be the first to add one.',
      prod_type: 'Type of product', prod_type_ph: 'furniture', prod_name: 'Product name', prod_name_ph: 'gaming chair', prod_image: 'Product image',
      prod_desc: 'Description (at least 2 sentences)', prod_desc_ph: 'Describe the product. Say what condition it is in.', prod_add: 'Add product', prod_price: 'Price (EGP)', prod_egp: 'EGP',
      prod_added: 'Your product was added.', prod_missing: 'Please fill in all the fields.', prod_login: 'Log in to sell a product.',
      chat_attach: 'Attach a photo', chat_remove: 'Remove photo', chat_expand: 'Full screen', chat_shrink: 'Exit full screen', chat_photo: 'Photo',
      nav_new: 'New request', nav_orders: 'My orders', nav_track: 'Track a package', nav_admin: 'Admin',
      login: 'Log in', signup: 'Sign up', logout: 'Log out', theme: 'Theme', language: 'Language',
      hero_eyebrow: 'Self-driving delivery · Greater Cairo',
      hero_title: 'Send it. <em>We will drive it.</em>',
      hero_lead: 'A fully automated car collects your package and takes it to the receiver by the shortest route. Pick two places on the map and see the route before you pay.',
      cta_send: 'Send a package', cta_track: 'Track a package',
      stat_hours: 'Every day, 24/7', stat_weight: 'Max weight', stat_size: 'Max size', stat_free: 'Free edit or cancel',
      f1_t: 'Click to send', f1_d: 'Tap the pickup and the destination on the map. The shortest route lights up at once.',
      f2_t: 'Price before you pay', f2_d: 'The full price breakdown is shown first. Nothing is hidden.',
      f3_t: '15-minute free window', f3_d: 'Change the destination or cancel for free during the first 15 minutes.',
      f4_t: 'Photo check', f4_d: 'A photo of your item is checked before the car is sent. Sealed packages only.',
      how_title: 'How it works',
      h1_t: 'Choose the route', h1_d: 'Pick up and drop off on the map.',
      h2_t: 'Describe the package', h2_d: 'Size, weight, fragile or not, and the receiver\'s email.',
      h3_t: 'Photo and payment', h3_d: 'The photo is checked, then you see the price and confirm.',
      h4_t: 'Track and unlock', h4_d: 'Watch the car. The receiver opens the box with a one-time code.',
      footer_support: 'Support', footer_note: 'Prototype: the data on this site stays in your browser.',
      map_live: 'Live demo route', map_pick: 'Pick a place', garage: 'Garage',
      /* login */
      login_title: 'Welcome back', login_sub: 'Log in with your email and password.', password: 'Password', password_confirm: 'Repeat the password', password_hint: 'At least 8 characters, with a letter and a number.',
      login_demo_title: 'Demo accounts (click one to fill the form)', err_match: 'The two passwords are not the same.',
      demo_user: 'Customer', demo_admin: 'Admin',
      or_signup: 'or create an account', signup_title: 'Create your account', name: 'Full name', phone: 'Phone', email: 'Email',
      create_account: 'Create account', have_account: 'I already have an account', proto_note: 'Your password is stored only as a salted hash.',
      err_required: 'Please fill in all fields.', err_phone: 'Enter a valid phone number.', err_email: 'Enter a valid email address.', mail_sent: 'The delivery code was emailed to the receiver.', mail_later: 'The receiver gets the delivery code by email when the 15-minute edit window ends.',
      /* wizard */
      new_title: 'New delivery request',
      step_route: 'Route', step_package: 'Package', step_photo: 'Photo', step_confirm: 'Confirm',
      pickup: 'Pickup', destination: 'Destination', choose: 'Choose…', swap: 'Swap', reset: 'Reset',
      click_hint_1: 'Click a place on the map to set the pickup.', click_hint_2: 'Now click the destination.', click_hint_3: 'Click another place to change the destination.',
      route_ready: 'Shortest route found', distance: 'Distance', price_from: 'Price (small)', via: 'Route',
      same_place: 'Pickup and destination must be different places.',
      estimate_note: 'Delivery is the same day, within a few hours. Arrival times are estimates that depend on traffic.',
      size: 'Size', weight: 'Weight (kg)', fragile: 'Fragile item', receiver_email: 'Receiver email',
      small: 'Small', medium: 'Medium', large: 'Large', upto: 'up to', extra: 'extra',
      limits_note: 'Maximum 30 × 30 × 30 cm and 3 kg, including packaging.',
      err_weight: 'Weight must be more than 0 and at most 3 kg.', err_route: 'Choose a pickup and a destination first.',
      photo_title: 'Photo of your item', photo_hint: 'Take the photo before sealing the package. Drop a file here or click to choose.',
      photo_sim: 'The photo is checked on the server by a YOLO object-detection model.', try_sample: 'No photo handy? Try a sample:',
      sample_ok: 'A parcel', sample_unclear: 'A blurry parcel', sample_bad: 'People',
      scanning: 'Checking your photo…',
      photo_ok: 'Photo approved. Nothing prohibited was detected.',
      photo_unclear: 'The photo is unclear. Please take it again.', photo_attempt: 'Attempt {n} of 3',
      photo_bad: 'Photo rejected: a person or a prohibited item was detected.', photo_retake: 'Choose another photo',
      photo_review: 'After 3 unclear photos an admin will look at it. You can continue and we will tell you the result.',
      back: 'Back', next: 'Next', confirm_title: 'Review and confirm',
      price_start: 'Start fee', price_distance: 'Distance charge', price_size: 'Size charge', price_discount: 'First trip: 50% off', price_total: 'Total',
      pay_demo: 'Pay and confirm (demo)', pay_note: 'Demo payment: no card is used and nothing is charged.',
      send_review: 'Send for review', review_note: 'No payment now. An admin reviews the photo first.',
      order_created: 'Order {id} is confirmed', order_review: 'Order {id} was sent for photo review',
      summary: 'Summary', yes: 'Yes', no: 'No',
      /* orders */
      orders_title: 'My orders', orders_empty: 'No orders yet. Your first trip is 50% off.', open: 'Open',
      order: 'Order', status: 'Status', created: 'Created', price: 'Price', receiver: 'Receiver', package: 'Package',
      cancel_order: 'Cancel order', change_dest: 'Change destination', pay_now: 'Confirm and pay (demo)',
      free_window: 'Free edit or cancel window', window_over: 'The free window has ended. Cancelling now costs 50 EGP.',
      ring_note: 'Edit or cancel for free until the timer ends.',
      pickup_otp: 'Pickup code', pickup_otp_note: 'Type this code on the car keypad, then load the sealed package.',
      track_link: 'Receiver tracking: order ID {id} and the receiver\'s email.', copy_link: 'Copy link', copied: 'Link copied',
      timeline: 'Progress', eta_note: 'Estimated, based on current traffic. Not an exact time.',
      cancel_free: 'Are you sure you want to cancel order {id}? Cancelling is free.',
      cancel_fee: 'Are you sure you want to cancel order {id}? More than 15 minutes have passed, so a {fee} EGP fee will be charged.',
      cancel_done: 'Order {id} was cancelled.', cancel_done_fee: 'Order {id} was cancelled. A {fee} EGP fee will be charged.',
      confirm_yes: 'Yes, confirm', confirm_no: 'No, keep it',
      change_pick: 'New destination', change_summary: 'The route is {km} km. The price changes from {old} EGP to {new} EGP.',
      change_done: 'Order {id} will now go to {place}. New price: {price} EGP.',
      r_not_confirmed: 'This order is not confirmed yet.', r_picked: 'The car already has the package, so this can\'t be done.',
      r_closed: 'This order is already closed.', r_window: 'More than 15 minutes have passed since confirmation, so it can\'t be edited.',
      r_wrong: 'The destination can\'t be changed any more.',
      demo_title: 'Demo controls', demo_next: 'Next step (simulate the car)', demo_hint: 'Moves the order to its next status so you can see the whole trip.',
      demo_none: 'No more steps.',
      /* tracking */
      track_title: 'Track a package', track_sub: 'Enter the order ID and the receiver\'s email.', order_id: 'Order ID', find: 'Find order',
      not_found: 'I couldn\'t find an order with this ID. It may not have been created or confirmed. Please check the order ID and enter it again.',
      track_demo_hint: 'Try order 1003 with email receiver3@example.com.',
      api_down: 'The server is not reachable. Start the API and try again.', session_over: 'Your session ended. Please log in again.', loading: 'Loading…',
      to: 'To', car_here: 'The car has arrived',
      otp_title: 'Your delivery code', otp_sub: 'The car is at the destination. Type this code on the car keypad to open the box.',
      show_code: 'Show my code', keypad_title: 'Car keypad (demo)', keypad_sub: 'Type the code you received.', keypad_wrong: 'Wrong code. Try again.',
      delivered_title: 'Delivered!', delivered_sub: 'The box is open. Enjoy your package.', clear: 'Clear', ok: 'OK', close: 'Close',
      /* admin */
      admin_title: 'Admin', admin_review: 'Photos waiting for review', admin_all: 'All orders', approve: 'Approve', reject: 'Reject',
      admin_none: 'Nothing is waiting for review.', admin_only: 'This page is for admins only.',
      approved_note: 'Photo approved. The sender can now confirm and pay.', rejected_note: 'Photo rejected.',
      sender: 'Sender',
      /* statuses */
      s_created: 'Created', s_photo_review: 'Photo review', s_confirmed: 'Confirmed', s_heading_to_pickup: 'Car heading to pickup',
      s_picked_up: 'Picked up', s_in_transit: 'In transit', s_arrived: 'Arrived at destination', s_delivered: 'Delivered',
      s_cancelled: 'Cancelled', s_rejected: 'Rejected', s_returning: 'Returning to sender', s_returned: 'Returned to sender',
      egp: 'EGP', km: 'km', kg: 'kg', min: 'min', cm: 'cm',
      photo_to_admin: 'That was the third unclear photo. We are sending it to an admin to review.',
      review_wait_title: 'Waiting for an admin to review your photo', review_wait_note: 'If nobody answers before the timer ends, the request is rejected.',
      time_left: 'Time left', attempts: 'Attempts', photo_zoom: 'Photo', photo_deleted_note: 'The photo is deleted after the decision.',
      reject_title: 'Request rejected', reject_reason: 'Reason', reject_note: 'Note (optional)', reject_confirm: 'Reject request',
      rr_prohibited: 'A prohibited item is in the photo', rr_person: 'A person or an animal is visible', rr_oversized: 'The item is too big', rr_other: 'Other',
      rr_timeout: 'No admin answered within 10 minutes',
      chat_title: 'Wasel AI', chat_sub: 'Ask about prices, rules, or your orders.', chat_open: 'Open the assistant', chat_close: 'Close',
      chat_placeholder: 'Type your question…', chat_send: 'Send', chat_thinking: 'Thinking…',
      chat_new: 'New chat', chat_welcome: 'Hi! I can answer questions about Wasel, estimate a price, show your orders, and cancel an order or change its destination (I always ask you to confirm first).',
      chat_guest: 'You are not logged in. I can answer general questions, but I cannot see orders until you log in.',
      chat_error: 'The assistant is not available right now. Please try again in a moment.',
      chat_q1: 'How much is a trip of 10 km?', chat_q2: 'Where is my last order?', chat_q3: 'What can I send?',
      welcome: 'Hi, {name}', loggedout: 'You are logged out.',
    },
    ar: {
      nav_home: 'الرئيسية', nav_products: 'المنتجات',
      prod_title: 'المنتجات', prod_browse: 'تصفح المنتجات', prod_sell: 'اعرض منتجًا للبيع', prod_none: 'لا توجد منتجات بعد. كن أول من يضيف منتجًا.',
      prod_type: 'نوع المنتج', prod_type_ph: 'أثاث', prod_name: 'اسم المنتج', prod_name_ph: 'كرسي ألعاب', prod_image: 'صورة المنتج',
      prod_desc: 'الوصف (جملتان على الأقل)', prod_desc_ph: 'صف المنتج واذكر حالته.', prod_add: 'أضف المنتج', prod_price: 'السعر (بالجنيه)', prod_egp: 'جنيه',
      prod_added: 'تمت إضافة منتجك.', prod_missing: 'من فضلك املأ كل الحقول.', prod_login: 'سجّل الدخول لعرض منتج للبيع.',
      chat_attach: 'أرفق صورة', chat_remove: 'إزالة الصورة', chat_expand: 'ملء الشاشة', chat_shrink: 'الخروج من ملء الشاشة', chat_photo: 'صورة',
      nav_new: 'طلب جديد', nav_orders: 'طلباتي', nav_track: 'تتبع طرد', nav_admin: 'الإدارة',
      login: 'تسجيل الدخول', signup: 'إنشاء حساب', logout: 'تسجيل الخروج', theme: 'الوضع', language: 'اللغة',
      hero_eyebrow: 'توصيل ذاتي القيادة · القاهرة الكبرى',
      hero_title: 'ابعتها. <em>واحنا نوصلها.</em>',
      hero_lead: 'سيارة ذاتية القيادة بالكامل تستلم طردك وتوصله للمستلم بأقصر طريق. اختر مكانين على الخريطة وشوف الطريق قبل ما تدفع.',
      cta_send: 'أرسل طردًا', cta_track: 'تتبع طردًا',
      stat_hours: 'كل يوم، على مدار الساعة', stat_weight: 'أقصى وزن', stat_size: 'أقصى حجم', stat_free: 'تعديل أو إلغاء مجاني',
      f1_t: 'اضغط وأرسل', f1_d: 'اضغط على مكان الاستلام ثم مكان التسليم على الخريطة. يظهر أقصر طريق فورًا.',
      f2_t: 'السعر قبل الدفع', f2_d: 'تفاصيل السعر كاملة تظهر أولًا. لا شيء مخفي.',
      f3_t: '١٥ دقيقة مجانًا', f3_d: 'غيّر الوجهة أو ألغِ الطلب مجانًا خلال أول ١٥ دقيقة.',
      f4_t: 'فحص الصورة', f4_d: 'نفحص صورة الغرض قبل إرسال السيارة. الطرود المغلقة فقط.',
      how_title: 'كيف يعمل',
      h1_t: 'اختر الطريق', h1_d: 'حدد مكان الاستلام والتسليم على الخريطة.',
      h2_t: 'صف الطرد', h2_d: 'الحجم والوزن وهل هو قابل للكسر والبريد الإلكتروني للمستلم.',
      h3_t: 'الصورة والدفع', h3_d: 'نفحص الصورة ثم ترى السعر وتؤكد.',
      h4_t: 'تتبع وافتح', h4_d: 'تابع السيارة. المستلم يفتح الصندوق بكود لمرة واحدة.',
      footer_support: 'الدعم', footer_note: 'نموذج تجريبي: بيانات هذا الموقع تبقى في متصفحك.',
      map_live: 'طريق تجريبي مباشر', map_pick: 'اختر مكانًا', garage: 'الجراج',
      login_title: 'أهلًا بعودتك', login_sub: 'سجّل الدخول بالبريد الإلكتروني وكلمة المرور.', password: 'كلمة المرور', password_confirm: 'أعد كتابة كلمة المرور', password_hint: '٨ أحرف على الأقل، وتحتوي على حرف ورقم.',
      login_demo_title: 'حسابات تجريبية (اضغط على حساب لتعبئة النموذج)', err_match: 'كلمتا المرور غير متطابقتين.',
      demo_user: 'عميل', demo_admin: 'مدير',
      or_signup: 'أو أنشئ حسابًا', signup_title: 'أنشئ حسابك', name: 'الاسم الكامل', phone: 'الهاتف', email: 'البريد الإلكتروني',
      create_account: 'إنشاء الحساب', have_account: 'لدي حساب بالفعل', proto_note: 'تُحفظ كلمة المرور على شكل تجزئة مملّحة فقط.',
      err_required: 'من فضلك املأ كل الحقول.', err_phone: 'أدخل رقم هاتف صحيحًا.', err_email: 'أدخل بريدًا إلكترونيًا صحيحًا.', mail_sent: 'تم إرسال كود الاستلام إلى بريد المستلم.', mail_later: 'يصل كود الاستلام إلى المستلم بالبريد الإلكتروني عند انتهاء مهلة التعديل (١٥ دقيقة).',
      new_title: 'طلب توصيل جديد',
      step_route: 'الطريق', step_package: 'الطرد', step_photo: 'الصورة', step_confirm: 'التأكيد',
      pickup: 'الاستلام', destination: 'التسليم', choose: 'اختر…', swap: 'تبديل', reset: 'إعادة',
      click_hint_1: 'اضغط على مكان في الخريطة لتحديد الاستلام.', click_hint_2: 'الآن اضغط على مكان التسليم.', click_hint_3: 'اضغط على مكان آخر لتغيير التسليم.',
      route_ready: 'تم إيجاد أقصر طريق', distance: 'المسافة', price_from: 'السعر (صغير)', via: 'الطريق',
      same_place: 'يجب أن يختلف مكان الاستلام عن مكان التسليم.',
      estimate_note: 'التوصيل في نفس اليوم خلال ساعات قليلة. أوقات الوصول تقديرية وتعتمد على الزحام.',
      size: 'الحجم', weight: 'الوزن (كجم)', fragile: 'قابل للكسر', receiver_email: 'بريد المستلم الإلكتروني',
      small: 'صغير', medium: 'متوسط', large: 'كبير', upto: 'حتى', extra: 'إضافي',
      limits_note: 'الحد الأقصى ٣٠ × ٣٠ × ٣٠ سم و٣ كجم شاملة التغليف.',
      err_weight: 'يجب أن يكون الوزن أكبر من صفر وحتى ٣ كجم.', err_route: 'اختر مكان الاستلام والتسليم أولًا.',
      photo_title: 'صورة الغرض', photo_hint: 'التقط الصورة قبل تغليف الطرد. اسحب ملفًا هنا أو اضغط للاختيار.',
      photo_sim: 'يتم فحص الصورة على الخادم بواسطة نموذج YOLO لاكتشاف الأجسام.', try_sample: 'ليس لديك صورة؟ جرّب نموذجًا:',
      sample_ok: 'طرد', sample_unclear: 'طرد غير واضح', sample_bad: 'أشخاص',
      scanning: 'جاري فحص الصورة…',
      photo_ok: 'تم قبول الصورة. لم يتم اكتشاف أي شيء ممنوع.',
      photo_unclear: 'الصورة غير واضحة. من فضلك التقطها مرة أخرى.', photo_attempt: 'المحاولة {n} من 3',
      photo_bad: 'تم رفض الصورة: تم اكتشاف شخص أو غرض ممنوع.', photo_retake: 'اختر صورة أخرى',
      photo_review: 'بعد ٣ صور غير واضحة سيراجعها المسؤول. يمكنك المتابعة وسنخبرك بالنتيجة.',
      back: 'رجوع', next: 'التالي', confirm_title: 'راجع وأكّد',
      price_start: 'رسوم البداية', price_distance: 'رسوم المسافة', price_size: 'رسوم الحجم', price_discount: 'أول رحلة: خصم ٥٠٪', price_total: 'الإجمالي',
      pay_demo: 'ادفع وأكّد (تجريبي)', pay_note: 'دفع تجريبي: لا تُستخدم أي بطاقة ولا يتم خصم أي مبلغ.',
      send_review: 'أرسل للمراجعة', review_note: 'لا دفع الآن. يراجع المسؤول الصورة أولًا.',
      order_created: 'تم تأكيد الطلب {id}', order_review: 'تم إرسال الطلب {id} لمراجعة الصورة',
      summary: 'الملخص', yes: 'نعم', no: 'لا',
      orders_title: 'طلباتي', orders_empty: 'لا توجد طلبات بعد. أول رحلة لك بخصم ٥٠٪.', open: 'فتح',
      order: 'الطلب', status: 'الحالة', created: 'تاريخ الإنشاء', price: 'السعر', receiver: 'المستلم', package: 'الطرد',
      cancel_order: 'إلغاء الطلب', change_dest: 'تغيير الوجهة', pay_now: 'أكّد وادفع (تجريبي)',
      free_window: 'مهلة التعديل أو الإلغاء المجاني', window_over: 'انتهت المهلة المجانية. الإلغاء الآن يكلف ٥٠ جنيهًا.',
      ring_note: 'يمكنك التعديل أو الإلغاء مجانًا حتى ينتهي العداد.',
      pickup_otp: 'كود الاستلام', pickup_otp_note: 'اكتب هذا الكود على لوحة مفاتيح السيارة ثم ضع الطرد المغلق.',
      track_link: 'تتبع المستلم: رقم الطلب {id} والبريد الإلكتروني للمستلم.', copy_link: 'نسخ الرابط', copied: 'تم نسخ الرابط',
      timeline: 'التقدم', eta_note: 'تقديري حسب الزحام الحالي. ليس وقتًا مؤكدًا.',
      cancel_free: 'هل أنت متأكد أنك تريد إلغاء الطلب {id}؟ الإلغاء مجاني.',
      cancel_fee: 'هل أنت متأكد أنك تريد إلغاء الطلب {id}؟ مر أكثر من ١٥ دقيقة، لذلك سيتم خصم رسوم إلغاء {fee} جنيه.',
      cancel_done: 'تم إلغاء الطلب {id}.', cancel_done_fee: 'تم إلغاء الطلب {id}. سيتم خصم رسوم {fee} جنيه.',
      confirm_yes: 'نعم، أكّد', confirm_no: 'لا، أبقِه',
      change_pick: 'الوجهة الجديدة', change_summary: 'المسافة {km} كم، والسعر سيتغير من {old} جنيه إلى {new} جنيه.',
      change_done: 'سيتم توصيل الطلب {id} إلى {place}. السعر الجديد: {price} جنيه.',
      r_not_confirmed: 'هذا الطلب لم يتم تأكيده بعد.', r_picked: 'السيارة استلمت الطرد بالفعل، لذلك لا يمكن ذلك.',
      r_closed: 'هذا الطلب منتهي بالفعل.', r_window: 'مر أكثر من ١٥ دقيقة على التأكيد، لذلك لا يمكن تعديله.',
      r_wrong: 'لم يعد من الممكن تغيير الوجهة.',
      demo_title: 'أدوات العرض', demo_next: 'الخطوة التالية (محاكاة السيارة)', demo_hint: 'ينقل الطلب إلى حالته التالية لتشاهد الرحلة كاملة.',
      demo_none: 'لا توجد خطوات أخرى.',
      track_title: 'تتبع طردًا', track_sub: 'أدخل رقم الطلب والبريد الإلكتروني للمستلم.', order_id: 'رقم الطلب', find: 'ابحث عن الطلب',
      not_found: 'لم أتمكن من العثور على طلب بهذا الرقم. ربما لم يتم إنشاؤه أو تأكيده. يُرجى التحقق من رقم الطلب وإدخاله مرة أخرى.',
      track_demo_hint: 'جرّب الطلب 1003 مع البريد receiver3@example.com.',
      api_down: 'لا يمكن الوصول إلى الخادم. شغّل الـ API وحاول مرة أخرى.', session_over: 'انتهت الجلسة. من فضلك سجّل الدخول مرة أخرى.', loading: 'جاري التحميل…',
      to: 'إلى', car_here: 'وصلت السيارة',
      otp_title: 'كود التسليم الخاص بك', otp_sub: 'السيارة وصلت إلى الوجهة. اكتب هذا الكود على لوحة مفاتيح السيارة لفتح الصندوق.',
      show_code: 'أظهر الكود', keypad_title: 'لوحة مفاتيح السيارة (تجريبي)', keypad_sub: 'اكتب الكود الذي وصلك.', keypad_wrong: 'كود خاطئ. حاول مرة أخرى.',
      delivered_title: 'تم التسليم!', delivered_sub: 'الصندوق مفتوح. نتمنى لك يومًا سعيدًا.', clear: 'مسح', ok: 'حسنًا', close: 'إغلاق',
      admin_title: 'الإدارة', admin_review: 'صور بانتظار المراجعة', admin_all: 'كل الطلبات', approve: 'قبول', reject: 'رفض',
      admin_none: 'لا شيء بانتظار المراجعة.', admin_only: 'هذه الصفحة للمسؤولين فقط.',
      approved_note: 'تم قبول الصورة. يمكن للمرسل الآن التأكيد والدفع.', rejected_note: 'تم رفض الصورة.',
      sender: 'المرسل',
      s_created: 'تم الإنشاء', s_photo_review: 'مراجعة الصورة', s_confirmed: 'تم التأكيد', s_heading_to_pickup: 'السيارة في الطريق للاستلام',
      s_picked_up: 'تم الاستلام', s_in_transit: 'في الطريق', s_arrived: 'وصل إلى الوجهة', s_delivered: 'تم التسليم',
      s_cancelled: 'ملغي', s_rejected: 'مرفوض', s_returning: 'في طريق العودة للمرسل', s_returned: 'عاد للمرسل',
      egp: 'جنيه', km: 'كم', kg: 'كجم', min: 'دقيقة', cm: 'سم',
      photo_to_admin: 'كانت هذه الصورة الثالثة غير الواضحة. سنرسلها إلى المسؤول لمراجعتها.',
      review_wait_title: 'بانتظار مراجعة المسؤول لصورتك', review_wait_note: 'إذا لم يرد أحد قبل انتهاء العداد يتم رفض الطلب.',
      time_left: 'الوقت المتبقي', attempts: 'المحاولات', photo_zoom: 'الصورة', photo_deleted_note: 'تُحذف الصورة بعد اتخاذ القرار.',
      reject_title: 'تم رفض الطلب', reject_reason: 'السبب', reject_note: 'ملاحظة (اختياري)', reject_confirm: 'رفض الطلب',
      rr_prohibited: 'يوجد غرض ممنوع في الصورة', rr_person: 'يظهر شخص أو حيوان', rr_oversized: 'الغرض كبير جدًا', rr_other: 'أخرى',
      rr_timeout: 'لم يرد أي مسؤول خلال ١٠ دقائق',
      chat_title: 'مساعد واصل', chat_sub: 'اسأل عن الأسعار والقواعد وطلباتك.', chat_open: 'افتح المساعد', chat_close: 'إغلاق',
      chat_placeholder: 'اكتب سؤالك…', chat_send: 'إرسال', chat_thinking: 'جاري التفكير…',
      chat_new: 'محادثة جديدة', chat_welcome: 'أهلًا! أستطيع الإجابة عن أسئلتك عن واصل، وتقدير السعر، وعرض طلباتك، وإلغاء طلب أو تغيير وجهته (أطلب منك التأكيد دائمًا أولًا).',
      chat_guest: 'أنت لم تسجل الدخول. أستطيع الإجابة عن الأسئلة العامة لكن لا أرى الطلبات قبل تسجيل الدخول.',
      chat_error: 'المساعد غير متاح الآن. حاول مرة أخرى بعد قليل.',
      chat_q1: 'كم سعر رحلة مسافتها ١٠ كم؟', chat_q2: 'أين آخر طلب لي؟', chat_q3: 'ماذا يمكنني أن أرسل؟',
      welcome: 'أهلًا، {name}', loggedout: 'تم تسجيل الخروج.',
    },
  };

  /* ---------------------------------------------------------------- store: only preferences live in the browser.
     Orders, users and photos live in PostgreSQL and are read through the API (the same database the chatbot uses). */
  const KEY = 'wasel.web.prefs';
  W.KEY = KEY;
  const SAMPLE_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320"><rect width="480" height="320" fill="#2a3723"/><rect x="150" y="90" width="180" height="140" rx="10" fill="#dcbc98"/><rect x="150" y="90" width="180" height="34" rx="10" fill="#c9a77f"/><rect x="225" y="90" width="30" height="140" fill="#b9bba8" opacity=".7"/><text x="240" y="285" font-size="18" text-anchor="middle" fill="#e8e5dd" font-family="sans-serif">sample photo</text></svg>';
  W.SAMPLE_IMG = 'data:image/svg+xml;base64,' + btoa(SAMPLE_SVG);
  let S = { lang: null, theme: null };
  W.me = null;                       // the logged-in user, from GET /api/me (the login itself is an HttpOnly cookie)

  W.load = () => { try { Object.assign(S, JSON.parse(localStorage.getItem(KEY)) || {}); } catch (e) { /* first visit */ } return S; };
  W.save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* preferences are optional */ } };
  W.state = () => S;
  W.user = () => W.me;

  /* ---- talking to the server ---- */
  W.API = window.WASEL_API || '';      // the API serves this site, so the address is the same and the browser sends the login cookie by itself
  // Returns the JSON answer. On an error it throws an Error with .reason and .msg (text in the current language).
  W.api = async (path, opts = {}) => {
    const headers = { 'Content-Type': 'application/json' };
    let res;
    try {
      res = await fetch(W.API + '/api' + path, { method: opts.method || 'GET', headers, credentials: 'same-origin', body: opts.body ? JSON.stringify(opts.body) : undefined });
    } catch (e) {
      const err = new Error('network'); err.reason = 'network'; err.msg = W.t('api_down'); throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* no body */ }
    if (!res.ok) {
      const d = (data && data.detail) || {};
      const m = d.message ? (d.message[W.lang()] || d.message.en) : (typeof d === 'string' ? d : W.t('api_down'));
      const err = new Error(d.reason || 'error'); err.reason = d.reason || 'error'; err.status = res.status; err.msg = m;
      if (res.status === 401 && d.reason === 'not_logged_in' && W.me) { W.me = null; if (W.onLoggedOut) W.onLoggedOut(); }   // the session ended
      throw err;
    }
    return data;
  };
  W.apiMsg = (r) => (r && r.message ? (r.message[W.lang()] || r.message.en) : W.t('api_down'));

  // The server order (snake_case, seconds) -> the shape the pages use (ms, camelCase).
  // The two countdowns are counted from the moment the answer arrived, so the browser clock does not matter.
  W.norm = (a) => ({
    id: a.id, senderId: a.sender_id, senderName: a.sender_name, receiverEmail: a.receiver_email, receiverNotified: a.receiver_notified,
    pickup: a.pickup.id, dest: a.destination.id, size: a.size, weight: a.weight_kg, fragile: a.fragile,
    price: a.price_egp, fee: a.fee_egp, discount: a.first_trip_discount, status: a.status, km: a.distance_km,
    createdAt: Date.parse(a.created_at), confirmedAt: a.confirmed_at ? Date.parse(a.confirmed_at) : null,
    history: (a.history || []).map((h) => ({ status: h.status, at: Date.parse(h.at) })),
    pickupOtp: a.pickup_otp, rejectReason: a.reject_reason, rejectNote: a.reject_note,
    photo: a.photo, photoLabel: a.photo_label, photoAttempts: a.attempts,
    windowLeft0: a.window_left_s * 1000, reviewLeft0: a.review_left_s * 1000, fetchedAt: Date.now(),
  });
  W.REVIEW_MS = 10 * 60000;
  const age = (o) => Date.now() - o.fetchedAt;
  W.reviewLeft = (o) => Math.max(0, (o.reviewLeft0 || 0) - age(o));
  W.shrink = (dataUrl, max = 640) => new Promise((resolve) => {
    if (!dataUrl.startsWith('data:image/') || dataUrl.startsWith('data:image/svg')) return resolve(dataUrl);
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height));
      const cv = document.createElement('canvas'); cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
      cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
      resolve(cv.toDataURL('image/jpeg', 0.6));
    };
    img.onerror = () => resolve(dataUrl);
    img.src = dataUrl;
  });

  // One product with the four things the seller entered. Used by the Products page and by the chat.
  W.productCard = (p) => `<article class="product">
      <img src="${W.esc(W.API + p.image_url)}" alt="${W.esc(p.name)}" loading="lazy">
      <div><span class="chip">${W.esc(p.type)}</span><h3 dir="auto">${W.esc(p.name)}</h3><p dir="auto">${W.esc(p.description)}</p>${p.price_egp == null ? '' : `<b class="price">${W.money(p.price_egp)} ${W.t('prod_egp')}</b>`}</div>
    </article>`;

  /* ---------------------------------------------------------------- t() */
  W.lang = () => S.lang || 'en';
  W.t = (key, vars) => {
    let s = (STR[W.lang()] || STR.en)[key] ?? STR.en[key];
    if (s === undefined) { console.warn('missing text:', key); return key; }
    if (vars) for (const k in vars) s = s.replaceAll('{' + k + '}', vars[k]);
    return s;
  };
  W.placeName = (id) => (id === 'GARAGE' ? MAP.garage.name[W.lang()] : MAP.places[id].name[W.lang()]);
  W.placeIds = Object.keys(MAP.places);
  W.applyLang = () => {
    const l = W.lang();
    document.documentElement.lang = l;
    document.documentElement.dir = l === 'ar' ? 'rtl' : 'ltr';
  };
  W.applyTheme = () => {
    const th = S.theme || (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    document.documentElement.dataset.theme = th;
  };

  /* ---------------------------------------------------------------- shortest path (Dijkstra, same graph as the backend) */
  const P = MAP.points;
  const plen = (pts) => { let d = 0; for (let i = 1; i < pts.length; i++) d += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); return d; };
  W.plen = plen;
  const edges = MAP.roads.map((r) => {
    const pts = [P[r.from], ...(r.via || []), P[r.to]];
    return { a: r.from, b: r.to, pts, len: plen(pts) };
  });
  const adj = {};
  edges.forEach((e) => {
    (adj[e.a] = adj[e.a] || []).push({ to: e.b, e, rev: false });
    (adj[e.b] = adj[e.b] || []).push({ to: e.a, e, rev: true });
  });
  W.edges = edges;

  W.routeBetween = (from, to) => {
    if (from === to) return { nodes: [from], pts: [P[from]], units: 0, km: 0 };
    const dist = { [from]: 0 }, prev = {}, done = new Set();
    for (;;) {
      let u = null;
      for (const k in dist) if (!done.has(k) && (u === null || dist[k] < dist[u])) u = k;
      if (u === null || u === to) break;
      done.add(u);
      (adj[u] || []).forEach(({ to: v, e, rev }) => {
        const nd = dist[u] + e.len;
        if (dist[v] === undefined || nd < dist[v]) { dist[v] = nd; prev[v] = { u, e, rev }; }
      });
    }
    if (dist[to] === undefined) return null;
    const nodes = [to], segs = [];
    for (let c = to; c !== from; c = prev[c].u) { nodes.unshift(prev[c].u); segs.unshift(prev[c].rev ? [...prev[c].e.pts].reverse() : prev[c].e.pts); }
    const pts = [];
    segs.forEach((s) => s.forEach((p, i) => { if (pts.length === 0 || i > 0) pts.push(p); }));
    return { nodes, pts, units: dist[to], km: Math.round(dist[to] * MAP.kmPerUnit * 10) / 10 };
  };

  /* ---------------------------------------------------------------- price (same rules as pricing_tools.py) */
  const BANDS = [[10, 8], [15, 15], [20, 7], [25, 9], [30, 10], [Infinity, 7]];
  W.SIZES = { small: { cm: 15, fee: 0 }, medium: { cm: 25, fee: 15 }, large: { cm: 30, fee: 30 } };
  W.priceFor = (km, size, firstTrip) => {
    let left = km, from = 0, dist = 0;
    for (const [upto, rate] of BANDS) { const inBand = Math.min(left, upto - from); if (inBand > 0) dist += inBand * rate; left -= inBand; from = upto; if (left <= 0) break; }
    dist = Math.round(dist * 10) / 10;
    const subtotal = 50 + dist + W.SIZES[size].fee;
    const discount = firstTrip ? Math.round(subtotal * 5) / 10 : 0;
    return { start: 50, distance: dist, sizeFee: W.SIZES[size].fee, subtotal, discount, total: Math.round((subtotal - discount) * 10) / 10 };
  };

  /* ---------------------------------------------------------------- rules (same as order_actions.py) */
  // The server decides the real answer. These only switch the buttons on or off.
  W.windowLeft = (o) => Math.max(0, (o.windowLeft0 || 0) - (Date.now() - o.fetchedAt));
  W.inWindow = (o) => W.windowLeft(o) > 0;
  W.cancelRule = (o) => {
    if (['created', 'photo_review'].includes(o.status)) return { ok: true, fee: 0 };
    if (['picked_up', 'in_transit', 'arrived', 'returning'].includes(o.status)) return { ok: false, reason: 'r_picked' };
    if (!['confirmed', 'heading_to_pickup'].includes(o.status)) return { ok: false, reason: 'r_closed' };
    return { ok: true, fee: W.inWindow(o) ? 0 : 50 };
  };
  W.changeRule = (o) => {
    if (['created', 'photo_review'].includes(o.status)) return { ok: false, reason: 'r_not_confirmed' };
    if (!['confirmed', 'heading_to_pickup'].includes(o.status)) return { ok: false, reason: 'r_wrong' };
    if (!W.inWindow(o)) return { ok: false, reason: 'r_window' };
    return { ok: true };
  };

  /* ---------------------------------------------------------------- toast, modal, sound */
  W.toast = (msg, bad) => {
    const box = W.$('#toasts');
    const el = document.createElement('div');
    el.className = 'toast' + (bad ? ' bad' : '');
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  };
  W.modal = (html, opts = {}) => {
    const ov = document.createElement('div');
    ov.className = 'overlay';
    ov.innerHTML = `<div class="modal ${opts.cls || ''}" role="dialog" aria-modal="true">${html}</div>`;
    const close = () => ov.remove();
    ov.addEventListener('click', (e) => { if (e.target === ov && !opts.sticky) close(); });
    document.body.appendChild(ov);
    return { el: ov.firstElementChild, close };
  };
  W.beep = () => {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      [[880, 0], [1175, 0.18]].forEach(([f, t0]) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = 'sine'; o.frequency.value = f; o.connect(g); g.connect(ctx.destination);
        g.gain.setValueAtTime(0.0001, ctx.currentTime + t0);
        g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + t0 + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t0 + 0.3);
        o.start(ctx.currentTime + t0); o.stop(ctx.currentTime + t0 + 0.32);
      });
    } catch (e) { /* sound is optional */ }
  };

  /* ---------------------------------------------------------------- the map */
  const LABEL_POS = {
    N1: { dx: -9, dy: 1.8, anchor: 'end' }, N2: { dx: 9, dy: -4, anchor: 'start' }, N3: { dx: 9, dy: 1.8, anchor: 'start' },
    N4: { dx: 0, dy: -9, anchor: 'middle' }, N5: { dx: -9, dy: 1.8, anchor: 'end' }, N6: { dx: -9, dy: 1.8, anchor: 'end' },
  };
  const pathD = (pts) => 'M' + pts.map((p) => p[0] + ' ' + p[1]).join(' L ');

  W.createMap = (host, opts = {}) => {
    const svg = W.svgEl('svg', { viewBox: '148 48 144 308', class: 'map-svg', role: 'img' });
    svg.setAttribute('aria-label', 'Wasel road map');
    const gRoads = W.svgEl('g'), gRoute = W.svgEl('g'), gNodes = W.svgEl('g'), gCar = W.svgEl('g');
    svg.append(gRoads, gRoute, gNodes, gCar);

    edges.forEach((e) => gRoads.appendChild(W.svgEl('path', { d: pathD(e.pts), class: 'road-edge' })));
    edges.forEach((e) => gRoads.appendChild(W.svgEl('path', { d: pathD(e.pts), class: 'road' })));
    edges.forEach((e) => gRoads.appendChild(W.svgEl('path', { d: pathD(e.pts), class: 'road-dash' })));
    Object.keys(P).filter((k) => !/^N\d$/.test(k) && k !== 'GARAGE').forEach((k) => gRoads.appendChild(W.svgEl('circle', { cx: P[k][0], cy: P[k][1], r: 2.2, class: 'junction' })));

    const nodeEls = {};
    W.placeIds.forEach((id) => {
      const [x, y] = P[id];
      const g = W.svgEl('g', { class: 'node', transform: `translate(${x} ${y})`, tabindex: opts.interactive ? '0' : '-1' });
      g.dataset.id = id;
      g.append(W.svgEl('circle', { class: 'pulse', r: 6 }), W.svgEl('circle', { class: 'ring', r: 5.4 }), W.svgEl('circle', { class: 'core', r: 2.3 }));
      const lp = LABEL_POS[id];
      const label = W.svgEl('text', { x: lp.dx, y: lp.dy, 'text-anchor': lp.anchor, class: 'node-label' });
      g.appendChild(label);
      const pin = W.svgEl('g', { class: 'pin', transform: 'translate(5 -6)', opacity: 0 });
      pin.append(W.svgEl('circle', { r: 3.4, fill: 'var(--accent)' }), W.svgEl('text', { class: 'badge-pin', 'text-anchor': 'middle', y: 1.5 }));
      g.appendChild(pin);
      gNodes.appendChild(g);
      nodeEls[id] = { g, label, pin };
      if (opts.interactive) {
        const act = () => ctl.onNode && ctl.onNode(id);
        g.addEventListener('click', act);
        g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); act(); } });
      }
    });

    // garage
    const [gx, gy] = P.GARAGE;
    const garage = W.svgEl('g', { class: 'garage', transform: `translate(${gx} ${gy})` });
    garage.append(W.svgEl('rect', { x: -7, y: -5, width: 14, height: 10, rx: 2.5 }), W.svgEl('path', { d: 'M-4 3 L-4 -1 L0 -3.4 L4 -1 L4 3 Z', fill: 'var(--sand)', opacity: 0.9 }));
    const glabel = W.svgEl('text', { y: 12, 'text-anchor': 'middle', class: 'node-label' });
    garage.appendChild(glabel);
    gNodes.appendChild(garage);

    // car
    const car = W.svgEl('g', { class: 'car', opacity: 0 });
    car.append(
      W.svgEl('circle', { class: 'car-sensor', r: 6 }),
      W.svgEl('rect', { class: 'car-body', x: -5.5, y: -3, width: 11, height: 6, rx: 2 }),
      W.svgEl('rect', { class: 'car-win', x: -1.5, y: -2, width: 4, height: 4, rx: 1 }),
      W.svgEl('rect', { class: 'car-wheel', x: -4.2, y: -3.9, width: 2.6, height: 1.2, rx: .5 }),
      W.svgEl('rect', { class: 'car-wheel', x: 1.6, y: -3.9, width: 2.6, height: 1.2, rx: .5 }),
      W.svgEl('rect', { class: 'car-wheel', x: -4.2, y: 2.7, width: 2.6, height: 1.2, rx: .5 }),
      W.svgEl('rect', { class: 'car-wheel', x: 1.6, y: 2.7, width: 2.6, height: 1.2, rx: .5 }),
    );
    gCar.appendChild(car);

    host.innerHTML = '';
    host.classList.add('map-card');
    if (opts.caption) { const c = document.createElement('div'); c.className = 'map-caption'; c.textContent = opts.caption; host.appendChild(c); }
    host.appendChild(svg);

    let raf = 0;
    const ctl = {
      svg, onNode: null,
      relabel() {
        W.placeIds.forEach((id) => { nodeEls[id].label.textContent = W.placeName(id); nodeEls[id].label.classList.toggle('ar', W.lang() === 'ar'); });
        glabel.textContent = W.placeName('GARAGE'); glabel.classList.toggle('ar', W.lang() === 'ar');
      },
      select(pickup, dest) {
        W.placeIds.forEach((id) => {
          const n = nodeEls[id];
          const isP = id === pickup, isD = id === dest;
          n.g.classList.toggle('sel', isP || isD);
          n.pin.setAttribute('opacity', isP || isD ? 1 : 0);
          n.pin.lastChild.textContent = isP ? 'A' : isD ? 'B' : '';
        });
      },
      setRoutes(list, animate) {
        gRoute.innerHTML = '';
        list.forEach((r) => {
          if (!r || r.pts.length < 2) return;
          const d = pathD(r.pts);
          gRoute.appendChild(W.svgEl('path', { d, class: 'route-glow' }));
          const p = W.svgEl('path', { d, class: 'route' + (r.pre ? ' pre' : '') });
          gRoute.appendChild(p);
          if (animate && !r.pre) {
            const L = p.getTotalLength();
            p.style.strokeDasharray = L; p.style.strokeDashoffset = L;
            p.getBoundingClientRect();
            p.style.transition = 'stroke-dashoffset 1.1s ease';
            p.style.strokeDashoffset = 0;
            setTimeout(() => { p.style.strokeDasharray = ''; p.style.transition = ''; }, 1200);
          }
        });
      },
      hideCar() { cancelAnimationFrame(raf); car.setAttribute('opacity', 0); car.classList.remove('moving'); },
      setCar(pts, t) {
        cancelAnimationFrame(raf);
        const tmp = W.svgEl('path', { d: pathD(pts) });
        const L = tmp.getTotalLength();
        const at = (s) => tmp.getPointAtLength(Math.max(0, Math.min(L, s)));
        const p = at(t * L), q = at(t * L + 0.6), p0 = at(t * L - 0.6);
        const ang = (Math.atan2(q.y - p0.y, q.x - p0.x) * 180) / Math.PI;
        car.setAttribute('transform', `translate(${p.x} ${p.y}) rotate(${ang})`);
        car.setAttribute('opacity', 1);
        car.classList.remove('moving');
      },
      animateCar(pts, t0, t1, ms) {
        cancelAnimationFrame(raf);
        return new Promise((resolve) => {
          const start = performance.now();
          car.classList.add('moving');
          const step = (now) => {
            const k = Math.min(1, (now - start) / ms), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
            if (!svg.isConnected) return resolve();
            ctl.setCar(pts, t0 + (t1 - t0) * e);
            car.classList.add('moving');
            if (k < 1) raf = requestAnimationFrame(step); else { car.classList.remove('moving'); resolve(); }
          };
          raf = requestAnimationFrame(step);
        });
      },
    };
    ctl.relabel();
    return ctl;
  };
})();
